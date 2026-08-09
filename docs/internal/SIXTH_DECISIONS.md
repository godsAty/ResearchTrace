---
name: sixth-audit-decisions
description: Decisions for sixth audit recovery mission
type: project
---

# Sixth Audit Decisions

## D-6001: CLI errors must use stderr universally

**Decision:** Create `error_console = Console(stderr=True)` and a `fail()` helper. All CLI error paths use it, not just JSON mode.

**Why:** Current `_emit_error()` is only used in a few JSON branches. `_get_project_root()` and most error paths still use `console.print()` which writes to stdout. Test `test_init_uninitialized_git_repo_gives_clean_error` confirms this.

**How to apply:** Replace every `console.print("[red]Error:...")` with `fail()` or `error_console.print()`. Typer argument errors stay on stderr naturally.

---

## D-6002: Compare API requires exactly 2-4 runs

**Decision:** The test fixture must create 2 runs. 1 run → 400. 5+ runs → 400. Missing → 404. Ambiguous → 409.

**Why:** The current test creates 1 run then tries to compare, getting 400 (correct behavior, wrong test).

**How to apply:** Fix the test fixture, not the API.

---

## D-6003: Symlink resolution must stay within project root

**Decision:** When `follow_symlinks=true`, resolved targets outside project root are rejected with warning.

**Why:** Audit proved external files can be copied via symlinks, violating the "never copy outside project root" principle.

**How to apply:** Add `resolved.relative_to(project_root.resolve())` check in fs_collector.

---

## D-6004: Credential directory rules, not just basename patterns

**Decision:** Add path-prefix rules for `.ssh/`, `.aws/`, `.azure/`, `.config/gcloud/`, `.kube/`, `.docker/`.

**Why:** Current `SENSITIVE_FILE_PATTERNS` only matches basenames. `.aws/config` would not be caught.

**How to apply:** Add `SENSITIVE_DIR_PATTERNS` list checked against path prefixes.

---

## D-6005: Metric dedup must be a testable production function

**Decision:** Extract dedup logic from `run_service.py` into `metrics/dedup.py` as a standalone function.

**Why:** Current tests copy the dedup logic, allowing production and test code to drift independently.

**How to apply:** `from researchtrace.metrics.dedup import deduplicate_metrics` — tests call the real function.

---

## D-6006: Doctor must check real frontend, not just file existence

**Decision:** Doctor checks that `index.html` doesn't contain placeholder text and that `assets/*.js` exists.

**Why:** Current doctor reports "ok" for a 161-byte placeholder page.

**How to apply:** Update `_check_static_assets` in doctor_service.py.

---

## D-6007: Doctor repair must verify process death

**Decision:** Only mark runs as abandoned if owner PID is confirmed dead or run is older than a threshold.

**Why:** Blind `UPDATE runs SET status='abandoned' WHERE status='running'` can destroy live experiments.

**How to apply:** Add `owner_pid` field to Run model. Doctor checks PID liveness.

---

## D-6008: No fabrication of lock files, build artifacts, or test results

**Decision:** Never hand-write `package-lock.json`, `uv.lock`, or frontend build outputs.

**Why:** Audit explicitly prohibits this. Fabricated files create false confidence.

**How to apply:** If tools are unavailable, document in BLOCKERS.md and UNVERIFIED_CHANGES.md.

---

## D-6009: display_command must use proper quoting

**Decision:** Use `shlex.join()` on POSIX, `subprocess.list2cmdline()` on Windows.

**Why:** `" ".join(command)` is not reversible for arguments containing spaces, quotes, or special characters.

**How to apply:** Replace in run_service.py where display_command is set.

---

## D-6010: Resource monitor disabled state must be explicit

**Decision:** When monitoring is disabled, store `{"enabled": false, "wall_time_seconds": N}`.

**Why:** Current zero-filled fields are indistinguishable from real zero measurements.

**How to apply:** Modify resource_summary generation in run_service.py.
