"""Plugin system for ResearchTrace metric extractors.

To create a custom metric extractor, implement the MetricExtractor interface
from researchtrace.metrics.extractors and register it via entry points or
the MetricExtractorRegistry.

Example entry point in pyproject.toml:

    [project.entry-points."researchtrace.metric_extractors"]
    my_extractor = "mypackage.extractors:MyExtractor"

The extractor should implement:
    - extract_from_line(line: str) -> list[ExtractedMetric]
    - extract_from_file(path: Path) -> list[ExtractedMetric]
"""
