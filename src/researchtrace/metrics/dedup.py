"""Metric deduplication logic.

Only exact duplicate evidence is removed. Different values, different sources,
and repeated no-step observations are all preserved.
"""
from __future__ import annotations

from researchtrace.metrics.extractors import ExtractedMetric

SOURCE_PRIORITY: dict[str, int] = {
    "explicit_protocol": 0,
    "structured_json": 1,
    "structured_csv": 2,
    "inferred_log": 3,
    "manual": 4,
}


def _evidence_key(m: ExtractedMetric) -> tuple:
    """Create a key that identifies exact duplicate evidence."""
    return (m.name, m.step, m.epoch, m.numeric_value, m.text_value, m.source_type, m.source_reference)


def deduplicate_metrics(metrics: list[ExtractedMetric]) -> list[ExtractedMetric]:
    """Remove only exact duplicate evidence.

    Two metrics are considered duplicates if ALL of these match:
    name, step, epoch, numeric_value, text_value, source_type, source_reference.

    Different values at the same step are preserved (conflict evidence).
    Different sources for the same value are preserved (multi-evidence).
    """
    seen: set[tuple] = set()
    result: list[ExtractedMetric] = []
    for m in metrics:
        key = _evidence_key(m)
        if key not in seen:
            seen.add(key)
            result.append(m)
    return result
