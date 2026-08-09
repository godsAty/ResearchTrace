# Development Guide

This guide covers setting up a development environment for contributing to ResearchTrace.

## Prerequisites

| Tool | Minimum Version | Purpose |
|------|----------------|---------|
| Python | 3.10+ | Backend runtime |
| Node.js | 18+ | Frontend build |
| Git | 2.30+ | Version control |
| pip | 22+ | Python package management |
| npm | 8+ | Frontend package management |

## Backend Setup

### Clone and Install

```bash
# Clone the repository
git clone https://github.com/researchtrace/researchtrace.git
cd researchtrace

# Create a virtual environment (recommended)
python -m venv .venv

# Activate the virtual environment
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# Install in editable mode with dev dependencies
pip install -e ".[dev]"
```

### Verify Installation

```bash
# Check the CLI is available
rtrace --version

# Run the test suite
pytest

# Run with coverage
pytest --cov=researchtrace --cov-report=term-missing
```

## Project Structure

```
researchtrace/
  src/
    researchtrace/
      __init__.py
      cli/                # Typer CLI commands
        __init__.py
        commands/
      domain/             # Domain models and enums
        __init__.py
        models.py
        enums.py
      capture/            # Experiment capture engine
        __init__.py
        engine.py
        collectors/
      metrics/            # Metric extraction
        __init__.py
        registry.py
        extractors/
      security/           # Redaction and privacy
        __init__.py
        redactor.py
      storage/            # Database and object store
        __init__.py
        database.py
        object_store.py
        repositories/
      services/           # Application services
        __init__.py
        capture_service.py
        run_service.py
        metric_service.py
        report_service.py
        export_service.py
        replay_service.py
      api/                # FastAPI endpoints
        __init__.py
        app.py
        routers/
        schemas/
  web/                    # React frontend
    src/
    public/
    package.json
    vite.config.ts
    tsconfig.json
  tests/
    unit/
    integration/
    fixtures/
  scripts/
    build.py
  docs/
  pyproject.toml
```

## Code Quality Tools

### Linting

ResearchTrace uses [Ruff](https://docs.astral.sh/ruff/) for linting and formatting:

```bash
# Check for linting issues
ruff check .

# Auto-fix linting issues
ruff check --fix .

# Check formatting
ruff format --check .

# Auto-format
ruff format .
```

### Type Checking

ResearchTrace uses [mypy](https://mypy-lang.org/) for static type checking:

```bash
mypy src
```

### Configuration

Linting and type-checking configuration is in `pyproject.toml`:

```toml
[tool.ruff]
target-version = "py310"
line-length = 120

[tool.ruff.lint]
select = ["E", "F", "I", "N", "W", "UP", "B", "SIM", "TCH"]

[tool.mypy]
python_version = "3.10"
strict = true
```

## Testing

### Running Tests

```bash
# Run all tests
pytest

# Run specific test file
pytest tests/unit/test_redactor.py

# Run with verbose output
pytest -v

# Run with coverage
pytest --cov=researchtrace --cov-report=term-missing

# Run only fast tests (skip integration)
pytest -m "not integration"
```

### Test Organization

```
tests/
  unit/                   # Fast, isolated tests
    test_redactor.py
    test_metric_extractors.py
    test_object_store.py
    test_domain_models.py
  integration/            # Tests requiring filesystem or subprocess
    test_capture_engine.py
    test_cli_commands.py
    test_api_endpoints.py
  fixtures/               # Test data and helpers
    sample_logs/
    sample_configs/
  conftest.py             # Shared fixtures
```

### Writing Tests

```python
import pytest
from researchtrace.security.redactor import Redactor

class TestRedactor:
    """Tests for the secret redaction engine."""

    def test_redacts_openai_key(self):
        redactor = Redactor()
        log = "Using key sk-abc123def456 for API call"
        result = redactor.redact(log)
        assert "sk-abc123def456" not in result
        assert "[REDACTED:" in result

    def test_preserves_non_secret_content(self):
        redactor = Redactor()
        log = "Epoch 1/10 - loss: 0.45, accuracy: 0.89"
        result = redactor.redact(log)
        assert result == log

    @pytest.mark.parametrize("key", [
        "sk-abc123",
        "sk-ant-abc123",
        "ghp_abc123",
    ])
    def test_various_key_formats(self, key):
        redactor = Redactor()
        result = redactor.redact(f"key={key}")
        assert key not in result
```

### Fixtures

Common test fixtures are defined in `conftest.py`:

```python
@pytest.fixture
def tmp_project(tmp_path):
    """Create a temporary project directory with .researchtrace initialized."""
    (tmp_path / ".researchtrace").mkdir()
    (tmp_path / ".researchtrace.toml").write_text("version: 1\n")
    return tmp_path

@pytest.fixture
def sample_run_data():
    """Return a dictionary of sample run data for testing."""
    return {
        "command": "python train.py --seed 42",
        "exit_code": 0,
        "git_commit": "abc123def456",
        "git_branch": "main",
    }
```

## Frontend Setup

### Install Dependencies

```bash
cd web
npm install
```

### Development Server

```bash
npm run dev
```

This starts the Vite development server with hot module replacement. The frontend proxies API requests to the FastAPI backend (running separately via `uvicorn`).

### Running Frontend Tests

```bash
# Run all frontend tests
npm test

# Run in watch mode
npm run test:watch

# Run with coverage
npm run test:coverage
```

### Building for Production

```bash
npm run build
```

The production build is output to `web/dist/`. This is bundled into the Python package during the full build process.

### Frontend Technology Stack

| Technology | Purpose |
|------------|---------|
| React 18 | UI framework |
| TypeScript | Type-safe JavaScript |
| Vite | Build tool and dev server |
| TanStack Query | Data fetching and caching |
| Recharts | Data visualization |
| Tailwind CSS | Utility-first styling |
| Vitest | Unit testing |
| Playwright | End-to-end testing |

## Full Build

To build the complete package (frontend bundled into the Python package):

```bash
# From the project root
python scripts/build.py
```

This script:
1. Builds the frontend (`npm run build` in `web/`)
2. Copies the built assets to `src/researchtrace/web/static/`
3. Builds the Python package with frontend assets included

### Building the Python Package

```bash
# Build wheel and sdist
pip install build
python -m build

# The output is in dist/
ls dist/
# researchtrace-0.1.0.tar.gz
# researchtrace-0.1.0-py3-none-any.whl
```

## Database Migrations

ResearchTrace uses Alembic for database schema migrations:

```bash
# Generate a new migration
alembic revision --autogenerate -m "description_of_change"

# Apply migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1
```

## Debugging

### CLI Debugging

```bash
# Enable debug logging
RTRACE_LOG_LEVEL=DEBUG rtrace list

# Or use the flag
rtrace --debug list
```

### API Debugging

```bash
# Start the API with auto-reload
uvicorn researchtrace.api.app:app --reload --log-level debug

# Access the auto-generated docs
# http://localhost:8000/docs
```

### Database Inspection

```bash
# Direct SQLite access
sqlite3 .researchtrace/researchtrace.db

# Useful queries
.tables
.schema runs
SELECT id, command, exit_code, status FROM runs ORDER BY created_at DESC LIMIT 10;
```

## Release Process

1. Update version in `pyproject.toml` and `src/researchtrace/__init__.py`
2. Update `CHANGELOG.md` with release notes
3. Run the full test suite: `pytest`
4. Run linting and type checks: `ruff check . && mypy src`
5. Build the package: `python -m build`
6. Tag the release: `git tag v0.x.y`
7. Push the tag: `git push origin v0.x.y`
8. Upload to PyPI: `twine upload dist/*`
