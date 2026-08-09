"""Graphical entry point for starting or reusing ResearchTrace."""

from __future__ import annotations

import ctypes
import os
import sys
import traceback

os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True

from launcher_support import launch, write_log


def message(text: str, *, error: bool = False) -> None:
    flags = 0x10 if error else 0x40
    ctypes.windll.user32.MessageBoxW(None, text, "ResearchTrace", flags)


try:
    launch()
except Exception as exc:
    write_log(f"Launcher failure: {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
    message("ResearchTrace 无法启动。请查看本地 ResearchTrace 日志获取详细信息。", error=True)
