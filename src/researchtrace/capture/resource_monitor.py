"""Resource monitoring during experiment runs."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class ResourceSummary:
    """Summary of resource usage during a run."""
    peak_memory_bytes: int = 0
    cpu_time_user: float = 0.0
    cpu_time_system: float = 0.0
    wall_time_seconds: float = 0.0
    child_process_count: int = 0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "peak_memory_bytes": self.peak_memory_bytes,
            "cpu_time_user": self.cpu_time_user,
            "cpu_time_system": self.cpu_time_system,
            "wall_time_seconds": self.wall_time_seconds,
            "child_process_count": self.child_process_count,
        }


class ResourceMonitor:
    """Low-overhead resource monitor that polls a process tree."""

    def __init__(self, pid: int, interval: float = 2.0) -> None:
        self.pid = pid
        self.interval = interval
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._summary = ResourceSummary()

    def start(self) -> None:
        """Start monitoring in a background thread."""
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()

    def stop(self) -> ResourceSummary:
        """Stop monitoring and return the summary."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=self.interval + 2)
        return self._summary

    def _monitor_loop(self) -> None:
        """Polling loop for resource monitoring."""
        try:
            import psutil
            try:
                proc = psutil.Process(self.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                self._summary.warnings.append("Cannot access process for monitoring")
                return

            start_time = time.time()
            while not self._stop_event.is_set():
                try:
                    if not proc.is_running():
                        break

                    # Memory
                    try:
                        mem_info = proc.memory_info()
                        self._summary.peak_memory_bytes = max(
                            self._summary.peak_memory_bytes,
                            mem_info.rss,
                        )
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass

                    # CPU times
                    try:
                        cpu_times = proc.cpu_times()
                        self._summary.cpu_time_user = cpu_times.user
                        self._summary.cpu_time_system = cpu_times.system
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass

                    # Child processes
                    try:
                        children = proc.children(recursive=True)
                        child_mem = sum(
                            c.memory_info().rss
                            for c in children
                            if c.is_running()
                        )
                        self._summary.peak_memory_bytes = max(
                            self._summary.peak_memory_bytes,
                            mem_info.rss + child_mem,
                        )
                        self._summary.child_process_count = max(
                            self._summary.child_process_count,
                            len(children),
                        )
                    except (psutil.NoSuchProcess, psutil.AccessDenied, NameError):
                        pass

                except Exception as e:
                    self._summary.warnings.append(f"Resource monitoring error: {e}")

                self._stop_event.wait(self.interval)

            self._summary.wall_time_seconds = time.time() - start_time

        except ImportError:
            self._summary.warnings.append("psutil not available for resource monitoring")
            time.sleep(0)  # Allow stop event to be checked
