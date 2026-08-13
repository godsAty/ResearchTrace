"""Bounded Windows ProcessRunner lifecycle diagnostics for cleanup validation."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import psutil

from researchtrace.capture.process_runner import run_command


def _observe_identity(pid: int, create_time: float, deadline_seconds: float) -> dict[str, Any]:
    started = time.monotonic()
    samples: list[dict[str, Any]] = []
    while True:
        sample: dict[str, Any] = {"elapsed_seconds": time.monotonic() - started}
        try:
            process = psutil.Process(pid)
            observed_create_time = process.create_time()
            sample.update(
                {
                    "constructor": "success",
                    "create_time": observed_create_time,
                    "same_identity": abs(observed_create_time - create_time) < 0.01,
                }
            )
            try:
                sample["status"] = process.status()
            except psutil.Error as exc:
                sample["status_error"] = type(exc).__name__
            try:
                sample["is_running"] = process.is_running()
            except psutil.Error as exc:
                sample["is_running_error"] = type(exc).__name__
            try:
                sample["wait_result"] = process.wait(timeout=0)
            except psutil.TimeoutExpired:
                sample["wait_result"] = "timeout"
            except psutil.Error as exc:
                sample["wait_result"] = type(exc).__name__
        except psutil.NoSuchProcess:
            sample["constructor"] = "no_such_process"
        except psutil.AccessDenied:
            sample["constructor"] = "access_denied"
        samples.append(sample)
        if sample["constructor"] == "no_such_process":
            break
        if time.monotonic() - started >= deadline_seconds:
            break
        time.sleep(0.001)
    first = samples[0]
    if first["constructor"] == "no_such_process":
        classification = "not_observable_after_return"
    elif not first.get("same_identity", False):
        classification = "pid_reused_by_different_process"
    elif first.get("is_running"):
        classification = "same_process_still_alive"
    elif first.get("wait_result") != "timeout":
        classification = "same_process_terminated_but_object_observable"
    else:
        classification = "unknown"
    return {
        "classification": classification,
        "observable_duration_seconds": samples[-1]["elapsed_seconds"],
        "first": first,
        "last": samples[-1],
        "sample_count": len(samples),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--observation-deadline", type=float, default=0.1)
    args = parser.parse_args()
    if os.name != "nt":
        raise SystemExit("This diagnostic is Windows-only")
    if args.iterations <= 0 or args.observation_deadline < 0:
        raise SystemExit("Iterations must be positive and the deadline non-negative")

    records: list[dict[str, Any]] = []
    cwd = args.output.parent / "stress-work"
    cwd.mkdir(parents=True, exist_ok=True)
    for index in range(args.iterations):
        child_code = (
            "import json,psutil,subprocess,sys;"
            "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'],"
            "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);"
            "print(json.dumps({'pid':p.pid,'create_time':psutil.Process(p.pid).create_time()}),"
            "flush=True)"
        )
        result = run_command(
            [sys.executable, "-c", child_code],
            cwd,
            monitor_resources=False,
        )
        identity = json.loads(result.stdout_lines[0])
        observation = _observe_identity(
            identity["pid"], identity["create_time"], args.observation_deadline
        )
        cleanup = result.diagnostics.get("windows_job_cleanup")
        descendant_identities = result.diagnostics.get("descendant_identities")
        if not isinstance(descendant_identities, list):
            descendant_identities = []
        records.append(
            {
                "iteration": index + 1,
                "grandchild_pid": identity["pid"],
                "grandchild_create_time_at_start": identity["create_time"],
                "tracker_saw_grandchild": any(
                    item.get("pid") == identity["pid"]
                    for item in descendant_identities
                    if isinstance(item, dict)
                ),
                "windows_job_created": result.diagnostics.get("windows_job_created"),
                "windows_job_used": result.diagnostics.get("windows_job_used"),
                "windows_job_cleanup": cleanup,
                "after_return": observation,
                "warnings": result.warnings,
            }
        )

    classifications: dict[str, int] = {}
    for record in records:
        name = record["after_return"]["classification"]
        classifications[name] = classifications.get(name, 0) + 1
    evidence = {
        "platform": sys.platform,
        "iterations": args.iterations,
        "classifications": classifications,
        "active_zero_but_pid_still_observable_count": sum(
            bool(record["windows_job_cleanup"])
            and record["windows_job_cleanup"].get("active_at_wait_end") == 0
            and record["after_return"]["first"]["constructor"] == "success"
            for record in records
        ),
        "same_identity_alive_after_active_zero_count": sum(
            bool(record["windows_job_cleanup"])
            and record["windows_job_cleanup"].get("active_at_wait_end") == 0
            and record["after_return"]["classification"] == "same_process_still_alive"
            for record in records
        ),
        "pid_reuse_count": classifications.get("pid_reused_by_different_process", 0),
        "records": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in evidence.items() if key != "records"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
