"""Metric extractor registry and plugin system."""
from __future__ import annotations

from researchtrace.metrics.extractors import (
    CsvArtifactExtractor,
    ExplicitProtocolExtractor,
    GenericLogExtractor,
    JsonArtifactExtractor,
    MetricExtractor,
)


class MetricExtractorRegistry:
    """Registry of metric extractors."""

    def __init__(self) -> None:
        self._line_extractors: list[MetricExtractor] = []
        self._file_extractors: list[MetricExtractor] = []
        self._register_defaults()

    def _register_defaults(self) -> None:
        """Register built-in extractors."""
        self.register_line_extractor(ExplicitProtocolExtractor())
        self.register_line_extractor(GenericLogExtractor())
        self.register_file_extractor(JsonArtifactExtractor())
        self.register_file_extractor(CsvArtifactExtractor())

    def register_line_extractor(self, extractor: MetricExtractor) -> None:
        """Register an extractor that works on log lines."""
        self._line_extractors.append(extractor)

    def register_file_extractor(self, extractor: MetricExtractor) -> None:
        """Register an extractor that works on files."""
        self._file_extractors.append(extractor)

    def extract_from_line(self, line: str) -> list:
        """Extract metrics from a log line using all registered line extractors."""
        from researchtrace.metrics.extractors import ExtractedMetric
        metrics: list[ExtractedMetric] = []
        for extractor in self._line_extractors:
            try:
                metrics.extend(extractor.extract_from_line(line))
            except Exception:
                continue
        return metrics

    def extract_from_file(self, path: object) -> list:
        """Extract metrics from a file using all registered file extractors."""
        from researchtrace.metrics.extractors import ExtractedMetric
        from pathlib import Path
        if not isinstance(path, Path):
            path = Path(path)
        metrics: list[ExtractedMetric] = []
        for extractor in self._file_extractors:
            try:
                metrics.extend(extractor.extract_from_file(path))
            except Exception:
                continue
        return metrics
