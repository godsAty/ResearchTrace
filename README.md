<p align="center">
  <h1 align="center">ResearchTrace</h1>
  <p align="center"><strong>The local-first black box for computational research.</strong></p>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10--3.13-blue" alt="Python 3.10 through 3.13"></a>
</p>

<br />

---

## 🔎 The Problem

Computational research experiments are difficult to reproduce. Researchers modify code, change hyperparameters, switch datasets, and run experiments across days or weeks — but the exact conditions of each run are often lost. Manual note-taking is error-prone, and heavyweight platforms require code changes or infrastructure investment.

---

## 🧭 What ResearchTrace Does

ResearchTrace wraps your existing experiment commands and automatically captures everything needed to understand, compare, and reproduce your runs — without modifying your code.

```bash
rtrace init
rtrace run -- python train.py --seed 42 --lr 0.001
rtrace run -- python train.py --seed 42 --lr 0.01
rtrace compare <run1> <run2>
rtrace open
```

ResearchTrace records: command, timing, exit status, Git state, environment, logs, file changes, artifacts, and deterministic metrics — all stored locally in SQLite.

---

## ✅ Verified Setup

The currently verified modes are a **Windows source checkout** and a **local
wheel installed into a fresh Windows Python 3.13 virtual environment**. The
wheel was verified both with normal dependency resolution from official PyPI
and with a prepared offline wheelhouse. Linux and macOS installed-wheel runtime
verification is pending. ResearchTrace has not been published to PyPI, so a
future `pip install researchtrace` workflow is not yet advertised as available.

Pre-Wheel security consistency was rechecked on 2026-07-29. The frontend uses
React Router 7.18.1, which remains within a known advisory's affected version
range, and Python metadata declares `>=3.10,<3.14`. The advisory affects unstable
RSC APIs; ResearchTrace uses only the declarative SPA APIs and does not use the
affected unstable RSC surface, which is absent from source and the formal bundle.
This is a conditional risk acceptance for Pre-Wheel technical validation only,
not a claim that a formal release is risk-free. `release_ready=false`; this
checkpoint does not perform the breaking React Router 8 or React 19 migration.
Development toolchain advisories remain scheduled for a dedicated
breaking-upgrade task. The CI workflow is present and statically valid but has
not been observed running.

The Wheel audit now uses deterministic Windows, Linux, and macOS local-user-path
shapes instead of matching the current username as a plain word. Its regression
suite and the unchanged Wheel audit pass. The authorized Wheel-only verifier
subsequently passed 18/18 in a source-external environment, which was deleted.
This independent-audit closure remains partial only because ordinary deletion
of three test-cache roots is blocked by their Windows ACLs; ACLs were not
changed. The installed-wheel verification remains valid, but
`release_ready=false`.

```powershell
# From a Windows source checkout
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
cd web
npm ci
npm run build
cd ..

# Initialize and use ResearchTrace
rtrace init
rtrace run -- python train.py --seed 42
rtrace list
rtrace show <run-id>
rtrace open
```

For a local wheel, build only the wheel and install that file into a fresh
environment:

```powershell
# Build from the source checkout; this does not publish anything.
uv build --wheel

# Install the resulting local wheel in a fresh environment.
py -3.13 -m venv .wheel-venv
.\.wheel-venv\Scripts\python.exe -m pip install `
  .\dist\researchtrace-0.1.0-py3-none-any.whl
.\.wheel-venv\Scripts\rtrace.exe --help
```

This local-wheel procedure is distinct from editable source-checkout
installation and from any future PyPI installation. See
[Wheel and installed-wheel verification](docs/WHEEL_AND_INSTALLED_WHEEL_VERIFICATION.md).

### 🪟 Windows installer candidate

Windows users may install the locally built candidate
`dist/windows/ResearchTrace-Setup-0.1.0.exe`. It installs for the current user,
creates Start Menu shortcuts for starting, stopping, and uninstalling
ResearchTrace, and optionally creates a desktop shortcut. The installed
application does not require a preinstalled Python, Node.js, or npm. Installation
and first launch work offline because the installer contains CPython 3.13.2, the
audited ResearchTrace Wheel, all runtime dependencies, migrations, and the
production SPA.

The candidate was verified on the current Windows environment for silent
installation, first launch, single-instance reuse, loopback-only binding,
graceful stopping, uninstall, user-data preservation, and reinstall. The
installer is not code-signed and may trigger Windows reputation warnings. It is
an audit candidate, not a formal release. See
[Windows launcher and installer](docs/WINDOWS_LAUNCHER_AND_INSTALLER.md).

The minimum installer gate is Windows 10. Verification was performed on
Windows 10 22H2 x64; Windows 11 is allowed but has not been independently
verified, and Windows 8.1 or earlier is rejected. Build dependencies are pinned
by `uv.lock`, and the build script resolves the project from its own location
instead of a fixed absolute checkout path. The installer is unsigned, so
SmartScreen may show a warning. Installation and first launch are offline.

The latest independent second-closure audit rejected the superseded Windows
candidate's Runtime RECORD and sanitizer provenance chain. The replacement
workflow preserves every locked third-party Wheel member byte-for-byte,
validates all 33 RECORD files, and distinguishes hash-proven third-party
upstream paths from local path leakage. The previous `b8103e...` installer hash
is historical only. A newly rebuilt EXE and fresh dynamic freeze evidence are
required before the Windows installer is ready for independent recheck. Actual
Ubuntu CI execution, Windows 11, signing, SmartScreen reputation, and formal
release remain unverified.

The four workflows are intentionally distinct:

1. Source checkout: developer setup using editable Python and the frontend toolchain.
2. Local Wheel: install the audited Wheel into a user-managed Python environment.
3. Windows installer: use the self-contained per-user EXE; no system Python or Node.js required.
4. Future PyPI install: not available; ResearchTrace has not been published to PyPI.

---

## ✨ Key Features

- **Zero-intrusion capture** — wrap any command, no SDK imports needed
- **Automatic provenance** — Git state, environment, file changes, artifacts
- **Deterministic metrics** — extract from `RTRACE_METRIC` protocol, JSON, CSV, or logs
- **Privacy-first** — local-only by default, automatic secret redaction, no telemetry
- **Cross-platform design** — Windows source checkout and local wheel verified; Linux and macOS runtime verification pending
- **Fast web UI** — timeline, run details, comparison, reports
- **CLI + API + Web** — use from terminal, scripts, or browser
- **Content-addressed storage** — deduplicated artifact storage

---

## 📊 Comparison

| Feature | ResearchTrace | Git | MLflow | DVC | Manual Notes |
|---------|:---:|:---:|:---:|:---:|:---:|
| Zero-intrusion capture | Yes | No | No | No | N/A |
| Automatic Git state | Yes | Partial | Yes | Yes | No |
| Environment capture | Yes | No | Yes | No | No |
| File change detection | Yes | Partial | No | Yes | No |
| Log capture + redaction | Yes | No | Yes | No | No |
| Local-first (no server) | Yes | Yes | No | Yes | Yes |
| No telemetry | Yes | Yes | No | Yes | Yes |
| Web interface | Yes | No | Yes | No | No |
| Metric comparison | Yes | No | Yes | Partial | No |
| Works offline | Yes | Yes | Partial | Yes | Yes |

---

## 🏗️ Architecture

```
CLI / API / Web
      |
Application Services
      |
Domain Models & Interfaces
      |
Collectors | Repositories | Object Store | Adapters
```

- **CLI**: Typer-based command interface
- **API**: FastAPI with Pydantic models
- **Web**: React + TypeScript + Vite
- **Storage**: SQLAlchemy 2.x + SQLite + content-addressed object store
- **Capture**: Git, environment, filesystem, process, resource monitoring
- **Metrics**: Plugin-oriented extraction (explicit protocol, log parsing, JSON, CSV)
- **Security**: Log redaction, secret filtering, path safety

---

## 🔒 Privacy Statement

- All data stays on your machine by default
- No telemetry, no analytics, no accounts
- Secret environment variables are never recorded by default
- Logs are redacted for common secret patterns before storage
- Git remote URLs have credentials stripped
- See [docs/privacy.md](docs/privacy.md) for full details

---

## ⚠️ Current Limitations

- v0.1.0 is optimized for non-interactive computational workloads
- Interactive terminal applications are not fully supported
- No built-in remote synchronization (planned for future release)
- No Jupyter notebook integration yet (planned)
- GPU monitoring is best-effort (nvidia-smi based)

---

## 📖 Documentation

- [Architecture Guide](docs/architecture.md)
- [Data Model](docs/data-model.md)
- [Privacy Policy](docs/privacy.md)
- [Development Guide](docs/development.md)
- [Plugin Development](docs/plugin-development.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Wheel and installed-wheel verification](docs/WHEEL_AND_INSTALLED_WHEEL_VERIFICATION.md)
- [Windows launcher and installer](docs/WINDOWS_LAUNCHER_AND_INSTALLER.md)

---

## 🗺️ Roadmap

See [ROADMAP.md](ROADMAP.md) for planned features.

---

## 🛠️ Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup and guidelines.

---

## 📄 License

Apache License 2.0 — see [LICENSE](LICENSE).
