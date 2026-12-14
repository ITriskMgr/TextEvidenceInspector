"""Non-sensitive preferences. Only the interface locale is stored.

Passages, keys, key labels, file paths and results are never persisted.
"""
from __future__ import annotations

import json
from typing import Optional

from .export import atomic_write_text
from .i18n import LOCALES
from .resources import config_dir

ALLOWED = {"locale"}


def _path():
    return config_dir() / "preferences.json"


def load_locale() -> Optional[str]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = data.get("locale") if isinstance(data, dict) else None
    return value if value in LOCALES else None


def save_locale(value: str) -> None:
    if value not in LOCALES:
        return
    path = _path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, json.dumps({"locale": value}) + "\n")
    except OSError:
        pass  # preferences are a convenience; never block the workflow
