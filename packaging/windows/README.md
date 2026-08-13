# ResearchTrace Windows installer

This directory defines the offline, per-user Windows installer candidate for
ResearchTrace 0.1.0. It embeds official CPython 3.13.2 amd64, installs the
already-audited ResearchTrace wheel and binary-wheel dependencies into an
isolated runtime, and compiles an unsigned Inno Setup executable.

The installer does not modify PATH, register Python, create a service, add a
firewall rule, or delete user data during uninstall. User data remains under
`%LOCALAPPDATA%\ResearchTrace` and the default project remains under
`%USERPROFILE%\Documents\ResearchTrace Projects\Default Project`.

Run `build_windows_distribution.ps1` from the project root. Downloads and the
wheelhouse must be supplied in an external task-scoped temporary directory.
The entry point first exports the explicit `SourceCommit` directly from Git blob objects into the
external work root and writes its verified canonical source manifest to the evidence root. It
does not use working-tree or checkout-converted bytes as release source authority.
The script derives the project root from its own location, validates
`pyproject.toml`, `uv.lock`, `src/researchtrace`, and the audited Wheel hash, and
uses `download_locked_wheelhouse.py` to select exact Python 3.13 Windows amd64
binary Wheels from `uv.lock`. The installer requires Windows 10 or later; only
Windows 10 22H2 x64 has been independently verified, and Windows 11 remains
unverified. The unsigned installer may trigger SmartScreen.

The build downloads only the exact `uv.lock` URLs with PowerShell, verifies
every size and SHA-256, and then runs the downloader in offline validation mode.
`assemble_locked_runtime.py` deterministically extracts all locked Wheel members
without deleting third-party tests, demos, documentation, or binaries.
`verify_runtime_records.py` requires all 33 RECORD files to resolve, hash, and
size correctly. `sanitize_runtime_metadata.py` is limited to generated
`direct_url.json`, `__pycache__`, and `.pyc` cleanup; it never rewrites locked
third-party payload to hide upstream build paths.

The portability test suite keeps script-text checks cross-platform and guards
only tests that actually execute PowerShell. An actual Ubuntu CI run remains
unverified. Installation and first launch are offline; the installer remains
unsigned and is not release-ready.
