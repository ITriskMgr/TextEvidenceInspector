"""Google Drive access through the Google Drive for desktop synchronized folder.

The application itself never contacts Google. When Google Drive for desktop is
installed, Drive files appear as ordinary files (macOS: ~/Library/CloudStorage/
GoogleDrive-<account>/My Drive; Windows: a virtual drive such as G:\\My Drive).
Opening one may make Drive for desktop download it; that transfer is performed
by Google's client, outside this application.

Native Google Docs, Sheets and Slides appear as small shortcut files (.gdoc,
.gsheet, ...) that contain only a document identifier, not the text. They must
be exported as plain text first (File > Download > Plain text (.txt)).
"""
from __future__ import annotations

import os
import string
import sys
from pathlib import Path
from typing import List, Optional

GOOGLE_SHORTCUT_SUFFIXES = {".gdoc", ".gsheet", ".gslides", ".gdraw", ".gform", ".gmap",
                            ".gsite", ".gtable", ".gjam", ".gscript"}
_ROOT_NAMES = ("My Drive", "Mon disque", "Mi unidad", "Meine Ablage")


def is_google_shortcut(path) -> bool:
    return Path(str(path)).suffix.lower() in GOOGLE_SHORTCUT_SUFFIXES


def drive_roots() -> List[Path]:
    """Return the 'My Drive' folders of every Drive for desktop account found."""
    roots: List[Path] = []
    candidates: List[Path] = []
    if sys.platform == "darwin":
        cloud = Path.home() / "Library" / "CloudStorage"
        try:
            candidates = sorted(p for p in cloud.iterdir() if p.name.startswith("GoogleDrive-"))
        except OSError:
            candidates = []
        candidates += [p for p in Path("/Volumes").glob("GoogleDrive*")] if Path("/Volumes").exists() else []
    elif os.name == "nt":
        candidates = [Path(f"{letter}:\\") for letter in string.ascii_uppercase
                      if letter not in "ABC" and os.path.exists(f"{letter}:\\")]
        home_drive = Path.home() / "Google Drive"
        if home_drive.exists():
            candidates.append(home_drive)
    else:
        home_drive = Path.home() / "GoogleDrive"
        if home_drive.exists():
            candidates.append(home_drive)
    for base in candidates:
        for name in _ROOT_NAMES:
            try:
                if (base / name).is_dir():
                    roots.append(base / name)
                    break
            except OSError:
                continue
        else:
            if sys.platform == "darwin" and base.name.startswith("GoogleDrive-") and base.is_dir():
                roots.append(base)
    return roots


def default_root() -> Optional[Path]:
    roots = drive_roots()
    return roots[0] if roots else None


def is_in_drive(path) -> bool:
    try:
        resolved = Path(str(path)).resolve()
    except OSError:
        return False
    if sys.platform == "darwin" and "/Library/CloudStorage/GoogleDrive-" in str(resolved):
        return True
    for root in drive_roots():
        try:
            resolved.relative_to(root.resolve())
            return True
        except (ValueError, OSError):
            continue
    return False
