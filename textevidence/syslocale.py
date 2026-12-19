"""Detect the operating system's preferred UI language.

Apps launched from Finder usually have no LANG variable, so macOS is queried
through the AppleLanguages preference and Windows through
GetUserDefaultUILanguage. Environment variables are the last resort.
"""
from __future__ import annotations

import locale
import os
import subprocess
import sys


def _macos() -> str:
    try:
        out = subprocess.run(["/usr/bin/defaults", "read", "-g", "AppleLanguages"],
                             capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    for line in out.splitlines():
        line = line.strip().strip(",").strip('"')
        if line and line not in ("(", ")"):
            return line
    return ""


def _windows() -> str:
    try:
        import ctypes
        lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return locale.windows_locale.get(lcid, "")
    except (AttributeError, OSError):
        return ""


def system_locale() -> str:
    value = ""
    if sys.platform == "darwin":
        value = _macos()
    elif os.name == "nt":
        value = _windows()
    if not value:
        for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
            if os.environ.get(var):
                value = os.environ[var]
                break
    if not value:
        try:
            value = locale.getlocale()[0] or ""
        except ValueError:
            value = ""
    return value
