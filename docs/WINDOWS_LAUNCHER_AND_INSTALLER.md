# ResearchTrace Windows launcher and installer

## Candidate

The second-closure installer will be written to
`dist/windows/ResearchTrace-Setup-0.1.0.exe`. It is a current-user,
x64-compatible Inno Setup installer contract. It is not signed and is not a
formal release.

The 16,687,219-byte executable with SHA-256
`b8103e2243f067dd962ff4a89bcf39f1b127d827997cbc3608fc67debd18933f`
is the superseded pre-second-closure baseline only. The latest independent
audit rejected that candidate because its Runtime RECORD chain and sanitizer
scope were invalid and its dynamic freeze evidence was not handed off. That
hash must not be treated as the current distributable installer hash.

The minimum installer gate is Windows 10 (`MinVersion=10.0`). The independently
verified platform is Windows 10 22H2 x64 (build 19045). Windows 11 is
technically allowed by the installer but has not been independently verified.
Windows 8.1 and earlier are not supported for installation. This gate is not a
claim that every Windows 10 release has been tested.

## Installation

Double-click the installer, or use the following unattended form:

```powershell
.\ResearchTrace-Setup-0.1.0.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-
```

The default program directory is `%LOCALAPPDATA%\Programs\ResearchTrace`.
The Start Menu contains ResearchTrace, Stop ResearchTrace, and Uninstall
ResearchTrace. A desktop shortcut is optional and unchecked by default.

The installer contains an official CPython 3.13.2 amd64 embeddable runtime,
the audited ResearchTrace Wheel, binary runtime dependencies, migrations, and
the production Chinese/English SPA. It does not invoke pip, npm, or the network
during installation or first launch. It does not change PATH, register Python,
create a service, change firewall rules, or configure startup.

## First launch and reuse

ResearchTrace creates application state under `%LOCALAPPDATA%\ResearchTrace`
and initializes the default project at
`%USERPROFILE%\Documents\ResearchTrace Projects\Default Project` only when it
does not already exist. It selects a free port, binds only to `127.0.0.1`, waits
for `/api/v1/health`, and opens the Chinese SPA. A second click validates and
reuses the existing PID, port, and project. A stale state file is removed before
a replacement instance starts.

The state file is `%LOCALAPPDATA%\ResearchTrace\launcher-state.json`; launcher
configuration is `%LOCALAPPDATA%\ResearchTrace\launcher-config.json`; redacted
logs are under `%LOCALAPPDATA%\ResearchTrace\logs`.

## Stopping and uninstalling

Use the Stop ResearchTrace shortcut. The stop launcher verifies the recorded
process identity over a per-instance Windows named pipe and requests a bounded
graceful shutdown. Only after timeout may it terminate that verified PID tree;
it never searches for or terminates all Python or uvicorn processes.

Uninstall removes program files and installer-created shortcuts. It deliberately
preserves `%LOCALAPPDATA%\ResearchTrace` and projects under Documents, including
databases, artifacts, logs, and experiment history. To remove those data, first
back up anything needed, then delete those two user-owned locations manually.

## Runtime integrity contract

The 33 exact Windows Wheels are selected from `uv.lock` and hash-checked before
use. The runtime assembler extracts each Wheel member deterministically without
using `pip --target`, deleting third-party tests/examples, or rewriting binary,
Python, METADATA, license, README, or documentation bytes. A provenance manifest
maps every Wheel member to its Runtime target and records both hashes. All 33
`.dist-info/RECORD` files are then checked row by row for safe path resolution,
existence, base64url digest, size, and parse errors.

`direct_url.json`, `__pycache__`, and `.pyc` created by the local assembly
process may be removed. The sanitizer may update only the corresponding RECORD
rows; every other locked Wheel member is protected by its original hash.
Third-party upstream build paths are reported as provenance only when the
locked Wheel hash and member bytes prove their origin. Current-machine, current
user, project-checkout, task-temp, credential-shaped, and unclassified hits
remain blocking.

Windows-execution portability tests are skipped only on non-Windows systems or
when no PowerShell executable is available. Cross-platform static assertions
continue to run on Windows, Linux, and macOS. Ubuntu CI source compatibility has
been locally checked, but an actual Ubuntu CI run has not been verified.

## Verification status

The second-closure candidate was rebuilt and tested on Windows 10.0.19045.6466
x64 using real silent install, embedded-runtime launch, migration 005, ten API
endpoints, the Chinese SPA and current JS/CSS, repeated launch, graceful stop,
uninstall, data preservation, and reinstall. One TCP listener was present and
it was bound only to `127.0.0.1`. Process-image and network monitoring observed
zero system-Python, Node.js, npm, or external-network use by installation and
runtime.

The build derives the project root from the build script location, verifies the
project identity and audited Wheel SHA-256, and downloads the exact Python 3.13
Windows amd64 runtime closure from `uv.lock`. Broad re-resolution from the
Wheel's dependency ranges is not the default build path. Only binary Wheels are
accepted, and the installed runtime distribution names and versions are checked
against the lock before the installer is compiled.

The clean Runtime contains 33 locked distributions and 1,785 RECORD rows. All
RECORD paths, hashes, and sizes verify. All 1,711 third-party payload files are
byte-identical to their locked Wheels; modified payload files are zero. The
formal ResearchTrace Wheel remains 248,367 bytes with SHA-256
`481a0743527f5afee5b6701d0a1c0daaf725bc5d2a6fc8a16c6f739590ce3bea`.

The current installer is 16,736,241 bytes with SHA-256
`06e66a36b12a088ff1e2386056d79711134fcce6bcf1c19d5a7d293bd20e73c8`.
It is a candidate for independent recheck, not a formal release. The installer
is unsigned and Windows SmartScreen may display a reputation warning. Browser
Journey, actual Ubuntu/CI runtime, Linux installed-Wheel, macOS installed-Wheel,
and cross-platform verification remain incomplete. `ubuntu_ci_runtime_verified=false`,
`ci_runtime_verified=false`, `cross_platform_verified=false`,
`release_ready=false`, and `feature_freeze=true` remain in effect.
