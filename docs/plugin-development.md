# Plugin Development Guide

ResearchTrace uses a plugin architecture for metric extraction. This guide explains how to create, register, and test custom metric extractor plugins.

## Overview

Metric extractors are responsible for finding and parsing numeric values from experiment outputs. ResearchTrace ships with four built-in extractors, but you can add custom ones for specific frameworks, log formats, or output structures.

## The MetricExtractor Interface

All metric extractors implement the `MetricExtractor` abstract base class:

```python
from abc import ABC, abstractmethod
from pathlib import Path
from researchtrace.domain.models import Metric

class MetricExtractor(ABC):
    """Base interface for metric extractor plugins."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name for this extractor."""
        ...

    @property
    def priority(self) -> int:
        """Execution priority. Lower numbers run first. Default is 100."""
        return 100

    @abstractmethod
    def can_extract(self, source: Path, content: bytes) -> bool:
        """Return True if this extractor can handle the given source.

        Args:
            source: Path to the file or stream being evaluated.
            content: Raw bytes of the content.

        Returns:
            True if extract() should be called for this source.
        """
        ...

    @abstractmethod
    def extract(self, source: Path, content: bytes) -> list[Metric]:
        """Extract metrics from the source.

        Args:
            source: Path to the file or stream.
            content: Raw bytes of the content.

        Returns:
            List of extracted Metric objects.
        """
        ...
```

## Example: Custom Metric Extractor

Here is a complete example of a custom extractor that parses metrics from a hypothetical training framework's output format:

```python
from pathlib import Path
from researchtrace.metrics.extractors.base import MetricExtractor
from researchtrace.domain.models import Metric

class MyFrameworkExtractor(MetricExtractor):
    """Extract metrics from MyFramework's training output."""

    @property
    def name(self) -> str:
        return "my_framework"

    @property
    def priority(self) -> int:
        return 50  # Run before generic extractors

    def can_extract(self, source: Path, content: bytes) -> bool:
        """Check if the content is from MyFramework."""
        try:
            text = content.decode("utf-8", errors="replace")
            return "[MyFramework]" in text
        except Exception:
            return False

    def extract(self, source: Path, content: bytes) -> list[Metric]:
        """Parse MyFramework's metric output format.

        Expected format:
            [MyFramework] epoch: 1 | train_loss: 0.452 | val_loss: 0.523 | accuracy: 0.891
        """
        metrics = []
        text = content.decode("utf-8", errors="replace")

        for line in text.splitlines():
            if "[MyFramework]" not in line:
                continue

            parts = line.split("|")
            for part in parts:
                part = part.strip()
                if ":" not in part:
                    continue

                key, _, value_str = part.partition(":")
                key = key.strip().strip("[]MyFramework ")
                value_str = value_str.strip()

                if not key:
                    continue

                try:
                    value = float(value_str)
                except ValueError:
                    continue

                # Parse epoch if present
                step = 0
                if key == "epoch":
                    step = int(value)

                metrics.append(
                    Metric(
                        name=key,
                        value=value,
                        step=step,
                        source="my_framework_plugin",
                    )
                )

        return metrics
```

## Registering a Plugin

Plugins are registered via Python entry points in your package's `pyproject.toml`:

```toml
[project]
name = "my-researchtrace-plugin"
version = "0.1.0"
dependencies = ["researchtrace>=0.1.0"]

[project.entry-points."researchtrace.metrics.extractors"]
my_framework = "my_plugin.extractors:MyFrameworkExtractor"
```

### Entry Point Group

The entry point group is `researchtrace.metrics.extractors`. The entry point name should be a unique identifier for your extractor (typically the framework or format name).

### Installation

```bash
# Install your plugin package
pip install -e path/to/my-researchtrace-plugin

# Verify it's registered
rtrace doctor --check-plugins
```

## Built-in Extractors

### ExplicitProtocolExtractor

**Name:** `explicit_protocol`
**Priority:** 10 (highest — checked first)
**Source:** stdout

Parses lines matching the `RTRACE_METRIC` protocol:

```
RTRACE_METRIC|accuracy|0.95|1
RTRACE_METRIC|loss|0.123|1
```

Format: `RTRACE_METRIC|<name>|<value>|<step>`

This is the most reliable extraction method. Use it when you can modify your experiment code:

```python
print(f"RTRACE_METRIC|accuracy|{accuracy}|{epoch}")
print(f"RTRACE_METRIC|loss|{loss}|{epoch}")
```

### GenericLogExtractor

**Name:** `generic_log`
**Priority:** 80
**Source:** stdout, stderr, log files

Extracts metrics from common log patterns:

```
accuracy: 0.95
accuracy=0.95
accuracy = 0.95
[accuracy: 0.95]
loss: 0.123
val_loss = 0.456
```

This extractor is intentionally conservative to avoid false positives. It looks for known metric-like key names and validates that values are numeric.

### JsonArtifactExtractor

**Name:** `json_artifact`
**Priority:** 50
**Source:** `.json` files

Reads metric values from JSON files. Supports nested objects:

```json
{
  "metrics": {
    "accuracy": 0.95,
    "loss": 0.123
  },
  "epoch": 10
}
```

The extractor walks the JSON tree and extracts numeric values, flattening nested keys with `.` separators (e.g., `metrics.accuracy`).

### CsvExtractor

**Name:** `csv`
**Priority:** 60
**Source:** `.csv` files

Extracts metrics from CSV files. By default, reads the last row:

```csv
epoch,train_loss,val_loss,accuracy
1,0.8,0.9,0.6
2,0.5,0.6,0.8
3,0.3,0.4,0.9
```

The extractor would produce metrics from row 3: `train_loss=0.3`, `val_loss=0.4`, `accuracy=0.9`.

## Advanced: Custom Source Types

If your plugin needs to handle source types beyond stdout and file artifacts, you can implement additional interfaces:

```python
from researchtrace.metrics.extractors.base import StreamExtractor

class TensorBoardExtractor(StreamExtractor):
    """Extract metrics from TensorBoard event files."""

    def can_extract_stream(self, event_dir: Path) -> bool:
        return (event_dir / "events.out.tfevents.*").exists()

    def extract_stream(self, event_dir: Path) -> list[Metric]:
        # Use tensorboard.backend.event_processing to parse
        ...
```

## Testing Your Plugin

### Unit Tests

```python
import pytest
from my_plugin.extractors import MyFrameworkExtractor

class TestMyFrameworkExtractor:
    def setup_method(self):
        self.extractor = MyFrameworkExtractor()

    def test_can_extract_recognizes_format(self):
        content = b"[MyFramework] epoch: 1 | train_loss: 0.452"
        assert self.extractor.can_extract(Path("stdout"), content) is True

    def test_can_extract_rejects_other_formats(self):
        content = b"Normal training output without framework marker"
        assert self.extractor.can_extract(Path("stdout"), content) is False

    def test_extract_parses_metrics(self):
        content = b"[MyFramework] epoch: 1 | train_loss: 0.452 | val_loss: 0.523"
        metrics = self.extractor.extract(Path("stdout"), content)

        names = {m.name for m in metrics}
        assert "train_loss" in names
        assert "val_loss" in names

        train_loss = next(m for m in metrics if m.name == "train_loss")
        assert train_loss.value == pytest.approx(0.452)

    def test_extract_handles_malformed_output(self):
        content = b"[MyFramework] epoch: not_a_number | train_loss: 0.452"
        metrics = self.extractor.extract(Path("stdout"), content)

        # Should skip malformed entries, extract valid ones
        assert len(metrics) == 1
        assert metrics[0].name == "train_loss"
```

### Integration Tests

```python
import pytest
from researchtrace.metrics.registry import MetricExtractorRegistry

@pytest.fixture
def registry():
    """Create a registry with all plugins loaded."""
    return MetricExtractorRegistry.from_entry_points()

def test_plugin_is_discovered(registry):
    names = [e.name for e in registry.extractors]
    assert "my_framework" in names
```

## Best Practices

1. **Return early from `can_extract`**: This method is called for every artifact. Make it fast and accurate to avoid unnecessary work.

2. **Handle encoding gracefully**: Content may contain non-UTF-8 bytes. Use `content.decode("utf-8", errors="replace")`.

3. **Be conservative with extraction**: Prefer false negatives (missing a metric) over false positives (extracting a non-metric value). Users can always add the explicit protocol.

4. **Use meaningful names**: The `name` property should clearly identify the extractor (e.g., `pytorch`, `tensorflow`, `wandb_csv`).

5. **Set appropriate priority**: Built-in extractors use priorities 10-100. Use priorities outside this range to run before or after builtins.

6. **Document expected formats**: Include clear docstrings with examples of the formats your extractor handles.

7. **Test with real and malformed data**: Include tests for edge cases: empty files, binary content, malformed entries, and mixed formats.

## Troubleshooting Plugins

### Plugin Not Loading

```bash
# Check if the plugin is installed
pip show my-researchtrace-plugin

# Verify entry points are registered
python -c "from importlib.metadata import entry_points; print([ep for ep in entry_points(group='researchtrace.metrics.extractors')])"

# Run doctor diagnostics
rtrace doctor --check-plugins
```

### Plugin Conflicts

If two plugins claim the same source, they are both executed. Duplicate metrics (same name, value, and step) are deduplicated. If metrics conflict (same name, different values), both are kept with their respective `source` identifiers.

### Debug Logging

```bash
RTRACE_LOG_LEVEL=DEBUG rtrace run -- python train.py
```

This shows which extractors were consulted and what they produced.
