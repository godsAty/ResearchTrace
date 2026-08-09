# Contributing to ResearchTrace

Thank you for your interest in contributing to ResearchTrace!

## Development Setup

### Prerequisites

- Python 3.10+
- Node.js 18+
- Git

### Backend Setup

```bash
# Clone the repository
git clone https://github.com/researchtrace/researchtrace.git
cd researchtrace

# Install Python dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run linting
ruff check .
ruff format --check .
mypy src
```

### Frontend Setup

```bash
cd web
npm install
npm run dev     # Development server
npm test        # Run tests
npm run build   # Build for production
```

### Full Build

```bash
# Build frontend and package
python scripts/build.py
```

## Architecture Orientation

See [docs/architecture.md](docs/architecture.md) for a detailed guide to the codebase structure.

Key directories:
- `src/researchtrace/cli/` — Command-line interface
- `src/researchtrace/domain/` — Domain models and enums
- `src/researchtrace/capture/` — Experiment capture engine
- `src/researchtrace/metrics/` — Metric extraction
- `src/researchtrace/security/` — Redaction and privacy
- `src/researchtrace/storage/` — Database and object store
- `src/researchtrace/services/` — Application services
- `src/researchtrace/api/` — FastAPI endpoints
- `web/` — React frontend

## Pull Request Checklist

- [ ] Tests pass (`pytest` and `npm test`)
- [ ] Linting passes (`ruff check .`)
- [ ] Type checking passes (`mypy src`)
- [ ] New features have tests
- [ ] Public APIs have docstrings
- [ ] CHANGELOG.md is updated

## Creating a Metric Plugin

See [docs/plugin-development.md](docs/plugin-development.md).

1. Implement the `MetricExtractor` interface
2. Register via Python entry points
3. Add tests
4. Document the plugin
