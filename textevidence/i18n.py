"""Message catalogs and locale-aware formatting for en and fr-CA.

Catalogs are flat JSON objects mapping stable message IDs to strings with
{named} placeholders. Plural forms use the suffixes ".one" and ".other".
English uses "one" for exactly 1; French uses "one" for 0 and 1.
Machine-readable values (JSON numbers, hashes, offsets, method IDs) are never
localized.
"""
from __future__ import annotations

import json
import string
from datetime import datetime
from functools import lru_cache
from typing import Dict

from .resources import read_resource_text

LOCALES = ("en", "fr-CA")
DEFAULT_LOCALE = "en"
LANGUAGE_NAMES = {"en": "English", "fr-CA": "Français"}

NBSP = "\u00a0"
NNBSP = "\u202f"

_MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"],
    "fr-CA": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
              "septembre", "octobre", "novembre", "décembre"],
}


@lru_cache(maxsize=None)
def catalog(locale: str) -> Dict[str, str]:
    return json.loads(read_resource_text(f"locales/{locale}.json"))


def normalize_locale(value: str) -> str:
    """Map an OS or user locale string to a supported locale, defaulting to English."""
    if not value:
        return DEFAULT_LOCALE
    v = value.replace("_", "-").split(".")[0].split("@")[0].lower()
    if v.startswith("fr"):
        return "fr-CA"
    if v.startswith("en"):
        return "en"
    return DEFAULT_LOCALE


def placeholders(message: str):
    return sorted({name for _, name, _, _ in string.Formatter().parse(message) if name})


class Translator:
    def __init__(self, locale: str = DEFAULT_LOCALE):
        self.locale = locale if locale in LOCALES else DEFAULT_LOCALE
        self.messages = catalog(self.locale)
        self.fallback = catalog(DEFAULT_LOCALE)

    def has(self, key: str) -> bool:
        return key in self.messages or key in self.fallback

    def __call__(self, key: str, count=None, **params) -> str:
        if count is not None:
            form = "one" if (count == 1 or (self.locale == "fr-CA" and count == 0)) else "other"
            key = f"{key}.{form}"
            params.setdefault("count", self.number(count))
        template = self.messages.get(key) or self.fallback.get(key)
        if template is None:
            return key
        try:
            return template.format(**params)
        except (KeyError, IndexError, ValueError):
            return template

    # ---------------------------------------------------------------- formatting
    def number(self, value, decimals=None) -> str:
        if isinstance(value, str):
            return value
        if decimals is None:
            text = f"{value:,}" if isinstance(value, int) else f"{value:,.3f}"
        else:
            text = f"{value:,.{decimals}f}"
        if self.locale == "fr-CA":
            text = text.replace(",", NNBSP).replace(".", ",")
            if text.startswith("-"):
                text = "−" + text[1:]
        return text

    def datetime(self, value: datetime) -> str:
        month = _MONTHS[self.locale][value.month - 1]
        tz = value.strftime("%Z") or value.strftime("%z")
        if self.locale == "fr-CA":
            return f"{value.day}{NBSP}{month}{NBSP}{value.year}, {value.hour}{NBSP}h{NBSP}{value.minute:02d} ({tz})"
        hour = value.hour % 12 or 12
        ampm = "a.m." if value.hour < 12 else "p.m."
        return f"{month} {value.day}, {value.year}, {hour}:{value.minute:02d} {ampm} ({tz})"

    def colon(self) -> str:
        """Label separator: French typography uses a nonbreaking space before the colon."""
        return f"{NBSP}:" if self.locale == "fr-CA" else ":"

    def quote(self, text: str) -> str:
        if self.locale == "fr-CA":
            return f"«{NBSP}{text}{NBSP}»"
        return f"“{text}”"
