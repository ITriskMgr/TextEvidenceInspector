"""Read-only bundled resources, resolved relative to the package (never the CWD).

Works from a source checkout, an installed package and a PyInstaller bundle
(where the package directory is unpacked under sys._MEIPASS).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent


def resource_path(relative: str) -> Path:
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        candidate = Path(frozen) / "textevidence" / relative
        if candidate.exists():
            return candidate
    return PACKAGE_DIR / relative


def read_resource_text(relative: str) -> str:
    return resource_path(relative).read_text(encoding="utf-8")


def read_resource_bytes(relative: str) -> bytes:
    return resource_path(relative).read_bytes()


EXAMPLES = ("marked", "control", "mixed")


def example_path(name: str) -> Path:
    return resource_path(f"data/examples/{name}.txt")


def demo_key() -> str:
    return read_resource_text("data/examples/example.key").rstrip("\r\n")


def config_dir(app: str = "TextEvidenceInspector") -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / app
