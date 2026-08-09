"""Graphical entry point for stopping the verified ResearchTrace instance."""

from __future__ import annotations

import ctypes
import os
import sys
import traceback

os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True

from launcher_support import stop, write_log


def message(text: str, *, error: bool = False) -> None:
    flags = 0x10 if error else 0x40
    ctypes.windll.user32.MessageBoxW(None, text, "ResearchTrace", flags)


try:
    result = stop()
    if not result.get("already_stopped"):
        message("ResearchTrace 已停止。")
except Exception as exc:
    write_log(f"Stop failure: {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
    message("无法安全停止ResearchTrace：目标进程身份未通过验证或未在超时内退出。", error=True)
