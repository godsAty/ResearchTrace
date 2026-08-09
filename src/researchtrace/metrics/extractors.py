"""Metric extractors for different data sources."""
from __future__ import annotations

import csv
import io
import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from researchtrace.domain.enums import MetricSourceType


@dataclass
class ExtractedMetric:
    """A metric extracted from an experiment output."""
    name: str
    numeric_value: Optional[float] = None
    text_value: Optional[str] = None
    step: Optional[int] = None
    epoch: Optional[int] = None
    unit: Optional[str] = None
    direction: Optional[str] = None
    source_type: str = MetricSourceType.MANUAL.value
    source_reference: Optional[str] = None
    confidence: float = 1.0


class MetricExtractor(ABC):
    """Base class for metric extractors."""

    @abstractmethod
    def extract_from_line(self, line: str) -> list[ExtractedMetric]:
        """Extract metrics from a single log line."""
        ...

    def extract_from_file(self, path: Path) -> list[ExtractedMetric]:
        """Extract metrics from a file. Override for file-based extractors."""
        return []


class ExplicitProtocolExtractor(MetricExtractor):
    """Extract metrics from RTRACE_METRIC protocol lines.

    Supports two formats:
    1. JSON: RTRACE_METRIC {"name":"accuracy","value":0.93,"step":1}
    2. Key-value: RTRACE_METRIC accuracy=0.93 step=1
    """

    JSON_PATTERN = re.compile(r'RTRACE_METRIC\s+(\{.+\})')
    KV_PATTERN = re.compile(r'RTRACE_METRIC\s+(.+)')

    # Fields that are metadata, not metric names
    METADATA_FIELDS = {"step", "epoch", "unit", "direction", "confidence", "source", "name", "value", "text"}

    def extract_from_line(self, line: str) -> list[ExtractedMetric]:
        # Try JSON format first
        json_match = self.JSON_PATTERN.search(line)
        if json_match:
            return self._extract_json(json_match.group(1))

        # Try key=value format
        kv_match = self.KV_PATTERN.search(line)
        if kv_match:
            return self._extract_key_value(kv_match.group(1).strip())

        return []

    def _extract_json(self, json_str: str) -> list[ExtractedMetric]:
        try:
            data = json.loads(json_str)
        except (json.JSONDecodeError, ValueError):
            return []

        if not isinstance(data, dict) or "name" not in data:
            return []

        metric = ExtractedMetric(
            name=str(data["name"]),
            numeric_value=data.get("value"),
            text_value=str(data.get("text")) if "text" in data and "value" not in data else None,
            step=data.get("step"),
            epoch=data.get("epoch"),
            unit=data.get("unit"),
            direction=data.get("direction"),
            source_type=MetricSourceType.EXPLICIT_PROTOCOL.value,
            source_reference="RTRACE_METRIC JSON",
            confidence=data.get("confidence", 1.0),
        )
        if metric.numeric_value is not None:
            try:
                metric.numeric_value = float(metric.numeric_value)
            except (TypeError, ValueError):
                metric.text_value = str(metric.numeric_value)
                metric.numeric_value = None
        return [metric]

    def _extract_key_value(self, kv_str: str) -> list[ExtractedMetric]:
        """Parse key=value pairs, separating metric data from metadata."""
        pairs = re.findall(r'(\w[\w.]*)\s*=\s*([^\s,;]+)', kv_str)
        if not pairs:
            return []

        metadata = {}
        metric_fields = []

        for key, value in pairs:
            lower_key = key.lower()
            if lower_key in self.METADATA_FIELDS:
                metadata[lower_key] = value
            else:
                metric_fields.append((key, value))

        # If 'name' is specified, use it; otherwise first non-metadata field is the name
        if "name" in metadata:
            metric_name = metadata["name"]
            metric_value = metadata.get("value")
            metric_fields_for_output = [(metric_name, metric_value)] if metric_value else []
        else:
            if not metric_fields:
                return []
            metric_name, metric_value = metric_fields[0]

        # Parse numeric value
        num_value = None
        text_val = None
        raw_value = metric_value if "name" in metadata else metric_fields[0][1]
        try:
            num_value = float(raw_value)
        except (ValueError, TypeError):
            text_val = raw_value

        # Parse step/epoch
        step_val = None
        epoch_val = None
        if "step" in metadata:
            try:
                step_val = int(metadata["step"])
            except ValueError:
                pass
        if "epoch" in metadata:
            try:
                epoch_val = int(metadata["epoch"])
            except ValueError:
                pass

        # Parse confidence
        conf = 1.0
        if "confidence" in metadata:
            try:
                conf = float(metadata["confidence"])
            except ValueError:
                pass

        metric = ExtractedMetric(
            name=metric_name,
            numeric_value=num_value,
            text_value=text_val,
            step=step_val,
            epoch=epoch_val,
            unit=metadata.get("unit"),
            direction=metadata.get("direction"),
            source_type=MetricSourceType.EXPLICIT_PROTOCOL.value,
            source_reference="RTRACE_METRIC kv",
            confidence=conf,
        )
        return [metric]


class GenericLogExtractor(MetricExtractor):
    """Extract metrics from common log patterns.

    Recognizes patterns like:
    - loss=0.231
    - accuracy: 0.934
    - val_f1 = 0.881
    - objective 123.45
    """

    # Pattern: identifier followed by = or : or space, then a number
    PATTERN = re.compile(
        r'(?:^|\s)'
        r'([a-zA-Z_][a-zA-Z0-9_.]*)'  # metric name
        r'\s*[=:]\s*'                   # separator
        r'(-?\d+\.?\d*(?:[eE][+-]?\d+)?)'  # numeric value
    )

    # Patterns to exclude (not metrics)
    _EXCLUDE_PATTERNS = [
        re.compile(r'^(pid|ppid|uid|gid|pid=|port|error|warn|info|debug)', re.IGNORECASE),
        re.compile(r'(0x[0-9a-fA-F]+)'),  # memory addresses
        re.compile(r'(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'),  # IP addresses
        re.compile(r'(\d{4}-\d{2}-\d{2})'),  # dates
        re.compile(r'(\d{2}:\d{2}:\d{2})'),  # times
    ]

    def __init__(self, max_name_length: int = 50) -> None:
        self.max_name_length = max_name_length

    def extract_from_line(self, line: str) -> list[ExtractedMetric]:
        # Skip explicit protocol lines
        if "RTRACE_METRIC" in line:
            return []

        metrics = []
        for match in self.PATTERN.finditer(line):
            name = match.group(1)
            value_str = match.group(2)

            # Skip if name is too long (probably not a metric)
            if len(name) > self.max_name_length:
                continue

            # Skip excluded patterns
            if any(p.search(name) for p in self._EXCLUDE_PATTERNS):
                continue

            try:
                value = float(value_str)
            except ValueError:
                continue

            # Skip likely non-metric numbers
            if value == 0.0 and not value_str.startswith("0"):
                continue

            metrics.append(ExtractedMetric(
                name=name,
                numeric_value=value,
                source_type=MetricSourceType.INFERRED_LOG.value,
                source_reference=f"log line",
                confidence=0.6,
            ))

        return metrics


class JsonArtifactExtractor(MetricExtractor):
    """Extract metrics from JSON artifact files."""

    def __init__(self, max_bytes: int = 5_242_880, max_depth: int = 4) -> None:
        self.max_bytes = max_bytes
        self.max_depth = max_depth

    def extract_from_line(self, line: str) -> list[ExtractedMetric]:
        return []  # Not applicable for line-based extraction

    def extract_from_file(self, path: Path) -> list[ExtractedMetric]:
        """Extract numeric scalar fields from JSON files."""
        try:
            if path.stat().st_size > self.max_bytes:
                return []

            with open(path, "r", encoding="utf-8", errors="replace") as f:
                data = json.load(f)

            if not isinstance(data, dict):
                return []

            return self._extract_from_dict(data, path=str(path), depth=0)
        except (json.JSONDecodeError, OSError, ValueError):
            return []

    def _extract_from_dict(
        self, data: dict[str, Any], path: str, depth: int, prefix: str = ""
    ) -> list[ExtractedMetric]:
        """Recursively extract numeric values from a dict."""
        metrics = []
        if depth > self.max_depth:
            return metrics

        for key, value in data.items():
            full_key = f"{prefix}.{key}" if prefix else key

            if isinstance(value, (int, float)) and not isinstance(value, bool):
                metrics.append(ExtractedMetric(
                    name=full_key,
                    numeric_value=float(value),
                    source_type=MetricSourceType.STRUCTURED_JSON.value,
                    source_reference=path,
                    confidence=0.9,
                ))
            elif isinstance(value, dict):
                metrics.extend(
                    self._extract_from_dict(value, path, depth + 1, full_key)
                )

        return metrics


class CsvArtifactExtractor(MetricExtractor):
    """Extract metrics from CSV artifact files."""

    def __init__(self, max_bytes: int = 10_485_760, max_preview_rows: int = 100) -> None:
        self.max_bytes = max_bytes
        self.max_preview_rows = max_preview_rows

    def extract_from_line(self, line: str) -> list[ExtractedMetric]:
        return []  # Not applicable

    def extract_from_file(self, path: Path) -> list[ExtractedMetric]:
        """Extract metrics from CSV files, especially single-row result files."""
        try:
            if path.stat().st_size > self.max_bytes:
                return []

            with open(path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read(self.max_bytes)

            reader = csv.DictReader(io.StringIO(content))
            rows = []
            for i, row in enumerate(reader):
                if i >= self.max_preview_rows:
                    break
                rows.append(row)

            if not rows:
                return []

            metrics = []

            # If single-row file, extract all numeric fields as metrics
            if len(rows) == 1:
                for key, value in rows[0].items():
                    if key and value:
                        try:
                            num_val = float(value)
                            metrics.append(ExtractedMetric(
                                name=key.strip(),
                                numeric_value=num_val,
                                source_type=MetricSourceType.STRUCTURED_CSV.value,
                                source_reference=str(path),
                                confidence=0.9,
                            ))
                        except ValueError:
                            continue

            return metrics

        except (OSError, csv.Error, ValueError):
            return []
