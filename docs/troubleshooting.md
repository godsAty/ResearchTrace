# Troubleshooting Guide

Common issues and solutions when using ResearchTrace.

## Installation

### `pip install researchtrace` fails

**Symptom:** Installation error during `pip install`.

**Possible causes and solutions:**

1. **Unsupported Python version.** ResearchTrace requires Python 3.10 through 3.13. Check your version:
   ```bash
   python --version
   ```
   If below 3.10, install a newer Python from [python.org](https://www.python.org/downloads/).

2. **pip version too old.** Upgrade pip:
   ```bash
   python -m pip install --upgrade pip
   ```

3. **Dependency conflict.** Use a virtual environment to avoid conflicts:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # or .venv\Scripts\activate on Windows
   pip install researchtrace
   ```

### `rtrace` command not found after installation

**Symptom:** `rtrace: command not found` or `'rtrace' is not recognized`.

**Solutions:**

1. Verify the installation: `pip show researchtrace`
2. Check that the Scripts/bin directory is on your PATH:
   ```bash
   python -m researchtrace --version
   ```
3. If using a virtual environment, make sure it is activated
4. On Windows, try: `python -m researchtrace` instead of `rtrace`

---

## Project Initialization

### `rtrace init` fails with permission error

**Symptom:** `PermissionError` when running `rtrace init`.

**Solutions:**

1. Ensure you have write permission in the current directory
2. On Linux/macOS, check directory ownership: `ls -la`
3. Avoid initializing in system directories (`/usr`, `/etc`, etc.)

### `rtrace init` says project already initialized

**Symptom:** `Error: .researchtrace directory already exists`.

**Solutions:**

1. The project is already initialized. Use `rtrace list` to see existing runs.
2. To re-initialize (this does **not** delete existing data):
   ```bash
   rtrace init --force
   ```
3. To start fresh, delete the `.researchtrace` directory first:
   ```bash
   rm -rf .researchtrace/
   rtrace init
   ```

---

## Experiment Capture

### `rtrace run` reports "No such file or directory"

**Symptom:** The wrapped command fails with a file-not-found error.

**Solutions:**

1. Ensure the command exists and is on your PATH:
   ```bash
   which python
   python train.py --help
   ```
2. Use the full path to the executable:
   ```bash
   rtrace run -- /usr/bin/python3 train.py --seed 42
   ```
3. On Windows, use `python` or `py` rather than `python3`

### Command hangs or never finishes

**Symptom:** `rtrace run` appears to hang indefinitely.

**Possible causes:**

1. **Interactive command.** The experiment is waiting for user input (stdin). v0.1.0 does not fully support interactive commands. Modify your script to accept all configuration via command-line arguments or config files.

2. **Long-running command.** The experiment is genuinely running for a long time. Monitor progress:
   ```bash
   # In another terminal, check resource usage
   rtrace list
   ```

3. **Process waiting for GPU.** The experiment may be waiting for GPU resources. Check GPU availability with `nvidia-smi`.

### Exit code does not match expected behavior

**Symptom:** `rtrace run` shows a non-zero exit code even though the experiment appears to succeed.

**Possible causes:**

1. The script may exit with a non-zero code on warnings. Check stderr:
   ```bash
   rtrace show <run-id>
   ```
2. Some frameworks (e.g., PyTorch) set exit codes based on specific conditions. Review the stderr output in the run details.

### File changes not detected

**Symptom:** Expected artifacts are not captured.

**Solutions:**

1. Files matching `.gitignore` patterns are excluded by default. Check your `.gitignore`.
2. Add explicit ignore patterns to the project config file (`.researchtrace.toml`) if files are being excluded by other rules.
3. Large files (above the configured size limit) are skipped. Check configuration:
   ```bash
   cat .researchtrace.toml
   ```
4. Files written outside the project root are not captured.
5. Verify the file was actually written during the run (not cached from a previous run).

### stdout/stderr appears truncated

**Symptom:** Log output is incomplete in `rtrace show`.

**Solutions:**

1. Very large output streams may be truncated to protect database performance. The default limit is 10 MB per stream.
2. Redirect detailed logs to files and let ResearchTrace capture them as artifacts:
   ```bash
   rtrace run -- bash -c "python train.py 2>&1 | tee output.log"
   ```

---

## Metric Extraction

### Metrics not detected

**Symptom:** `rtrace show <run-id>` shows no metrics even though the experiment printed them.

**Solutions:**

1. **Use the explicit protocol** for reliable extraction:
   ```python
   print(f"RTRACE_METRIC|accuracy|{accuracy}|{epoch}")
   ```
   This is the most reliable method and works regardless of log format.

2. **Check the log output format.** The generic log extractor expects patterns like `key: value` or `key=value`. Ensure your framework's output matches these patterns.

3. **Check for JSON or CSV artifacts.** If your experiment writes metric files, they must have `.json` or `.csv` extensions.

4. **Enable debug logging** to see which extractors were tried:
   ```bash
   RTRACE_LOG_LEVEL=DEBUG rtrace run -- python train.py
   ```

### Metrics appear with wrong values

**Symptom:** Extracted metrics have unexpected values.

**Solutions:**

1. The generic log extractor may pick up non-metric key=value pairs. Use the explicit protocol to avoid ambiguity.
2. If multiple lines match the same metric name, the last value is used (for most extractors).
3. Check if a custom plugin is interfering: `rtrace doctor --check-plugins`

---

## Web Interface

### `rtrace open` shows a blank page

**Symptom:** The browser opens but shows a blank or error page.

**Solutions:**

1. The web UI assets may not be built. In development mode:
   ```bash
   cd web && npm run build
   ```
2. Check that the API server is running (it starts automatically with `rtrace open`).
3. Try clearing the browser cache or using a different browser.
4. Check the terminal for error messages from the API server.

### Web UI is slow with many runs

**Symptom:** The interface becomes sluggish with hundreds of runs.

**Solutions:**

1. Use filtering in the list view (by status, tag, or date range) to reduce the dataset.
2. Close unused browser tabs to free memory.
3. For very large numbers of runs (>1000), consider archiving old projects.

### Web UI cannot connect to API

**Symptom:** The web UI shows "Connection refused" or similar errors.

**Solutions:**

1. Ensure the API port (default: 8789) is not in use by another process.
2. Check firewall settings — the API binds to localhost only.
3. On Windows, check that the port is not blocked by Windows Defender.

---

## Comparison

### `rtrace compare` shows "insufficient runs"

**Symptom:** Cannot compare runs.

**Solutions:**

1. `rtrace compare` requires at least 2 and at most 4 run IDs.
2. Ensure the run IDs are valid: `rtrace list`
3. Run IDs can be abbreviated — use the short form shown in `rtrace list`.

### Metrics missing in comparison view

**Symptom:** Some metrics do not appear in the comparison table.

**Solutions:**

1. Only metrics with the same name across all compared runs are shown.
2. If run A has `accuracy` and run B has `acc`, they are treated as different metrics.
3. Rename or normalize metric names in your experiment code.

---

## Export and Replay

### Export bundle is very large

**Symptom:** The zip export file is unexpectedly large.

**Solutions:**

1. Large artifact files inflate the bundle. Check artifact sizes with `rtrace show <run-id>`.
2. Add large output directories to ignore patterns in `.researchtrace.toml` before running.
   ```
   data/
   checkpoints/
   ```
3. Configure a maximum artifact size in `.researchtrace.toml`.

### Replay shows different results

**Symptom:** Replaying a run produces different metrics or behavior.

**Possible causes:**

1. **Non-deterministic code.** The experiment uses random operations without a fixed seed.
2. **Changed dependencies.** Library versions differ between the original and replay runs.
3. **Changed data.** Dataset files have been modified since the original run.
4. **Changed environment.** Hardware, OS, or driver differences.

ResearchTrace records the Git state and environment to help diagnose these differences. Use `rtrace compare` to see what changed.

### Dry-run mode reports differences

**Symptom:** `rtrace replay --dry-run <run-id>` warns about differences.

**Explanation:** This is expected behavior. Dry-run mode compares the current environment to the original run's environment and reports differences (Git state, Python version, etc.). Review the differences to assess whether they will affect results.

---

## Health Diagnostics

### `rtrace doctor` reports issues

```bash
rtrace doctor
```

Common warnings and their meanings:

| Warning | Meaning | Action |
|---------|---------|--------|
| `Database needs migration` | Schema is outdated | Run `rtrace doctor --repair` |
| `Orphaned artifacts` | Objects in store not referenced by any run | Run `rtrace doctor --repair` to garbage collect |
| `Missing Git` | Git is not installed or not on PATH | Install Git |
| `Large database` | Database exceeds recommended size | Consider exporting and archiving old runs |
| `Plugin load error` | A metric plugin failed to load | Check plugin installation |

### `rtrace doctor --repair` does not fix the issue

If `--repair` does not resolve the problem:

1. Back up your data: `cp -r .researchtrace .researchtrace.backup`
2. Export important runs: `rtrace export <run-id>`
3. As a last resort, delete and re-initialize:
   ```bash
   rm -rf .researchtrace/
   rtrace init
   ```

---

## Platform-Specific Issues

### Windows

**Long path support:** If you encounter path-too-long errors, enable long path support in Windows:
1. Open Group Policy Editor (`gpedit.msc`)
2. Navigate to Computer Configuration > Administrative Templates > System > Filesystem
3. Enable "Enable Win32 long paths"

**Signal handling:** ResearchTrace forwards `CTRL_C_EVENT` to child processes on Windows. Some programs may not handle this gracefully. If your experiment does not terminate cleanly, try pressing Ctrl+C twice.

### macOS

**Python from Homebrew:** If using Homebrew Python, ensure you activate the correct virtual environment. Homebrew Python may conflict with system Python.

**Apple Silicon (M1/M2/M3):** ResearchTrace supports ARM64 natively. If you encounter build issues with dependencies, ensure you are using the ARM64 version of Python (not Rosetta).

### Linux

**GPU monitoring:** GPU monitoring requires `nvidia-smi` to be on PATH. Install the NVIDIA driver and CUDA toolkit if GPU monitoring reports "not available."

**Container environments:** When running inside Docker, the captured hostname and platform will reflect the container, not the host. This is expected behavior.

---

## Getting Help

If your issue is not covered here:

1. Run `rtrace doctor` for automated diagnostics
2. Enable debug logging: `RTRACE_LOG_LEVEL=DEBUG`
3. Check the [GitHub Issues](https://github.com/researchtrace/researchtrace/issues) page
4. Open a new issue with:
   - ResearchTrace version (`rtrace --version`)
   - Python version (`python --version`)
   - Operating system
   - Full command and error output
   - Output of `rtrace doctor`
