"""Input acquisition and validation.

The analyzed text is the exact decoded UTF-8 content. A leading byte order mark
is kept as U+FEFF and CRLF line endings are kept as "\\r\\n", so for an unedited
file the UTF-8 encoding of the analyzed text is byte-identical to the file and
both digests are equal. The report still records them as separate fields.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:  # pragma: no cover
    from .documents import Extraction

MAX_BYTES = 2_000_000

KIND_PASTE = "paste"
KIND_FILE = "file"
KIND_EXAMPLE = "example"
KIND_EDITED_FILE = "edited_file"
KIND_EDITED_EXAMPLE = "edited_example"


class InputError(ValueError):
    """Validation failure with a stable code and parameters for localization."""

    def __init__(self, code: str, **params):
        self.code = code
        self.params = params
        super().__init__(f"{code} {params}" if params else code)


@dataclass(frozen=True)
class SourceText:
    text: str
    kind: str
    name: Optional[str] = None            # display name (file basename); never a full path
    file_bytes: Optional[int] = None      # size of the original file, when read from disk
    file_sha256: Optional[str] = None     # digest of the original file bytes
    bom: bool = False
    line_endings: str = "none"            # none | lf | crlf | cr | mixed
    storage: str = "local"                # local | google_drive_for_desktop | google_docs_export | bundled_example | none
    document: Optional["Extraction"] = None  # set for Word, OpenDocument, Pages and Google Docs input
    network_used: bool = False            # True only for an explicit Google Docs import

    @property
    def text_bytes(self) -> int:
        return len(self.text.encode("utf-8"))


def detect_line_endings(text: str) -> str:
    crlf = text.count("\r\n")
    lone_cr = text.count("\r") - crlf
    lone_lf = text.count("\n") - crlf
    kinds = [k for k, n in (("crlf", crlf), ("cr", lone_cr), ("lf", lone_lf)) if n]
    if not kinds:
        return "none"
    return kinds[0] if len(kinds) == 1 else "mixed"


def validate_text(text: str) -> bytes:
    """Return the UTF-8 encoding of text or raise InputError."""
    try:
        raw = text.encode("utf-8")
    except UnicodeEncodeError as exc:  # lone surrogates from a broken clipboard
        raise InputError("input.malformed_text", position=exc.start) from None
    if len(raw) > MAX_BYTES:
        raise InputError("input.too_large", size=len(raw), limit=MAX_BYTES)
    if not text.replace("\ufeff", "").strip():
        raise InputError("input.empty")
    return raw


def decode_bytes(data: bytes, kind: str, name: Optional[str] = None) -> SourceText:
    if len(data) > MAX_BYTES:
        raise InputError("input.too_large", size=len(data), limit=MAX_BYTES)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError("input.malformed_utf8", position=exc.start) from None
    validate_text(text)
    return SourceText(text=text, kind=kind, name=name, file_bytes=len(data),
                      file_sha256=hashlib.sha256(data).hexdigest(),
                      bom=text.startswith("\ufeff"), line_endings=detect_line_endings(text))


def load_document(path, fmt: str, kind: str = KIND_FILE) -> SourceText:
    from . import documents
    try:
        size = os.path.getsize(path) if os.path.isfile(path) else 0
    except OSError as exc:
        raise InputError("input.read_failed", reason=exc.strerror or type(exc).__name__) from None
    if size > documents.MAX_CONTAINER_BYTES:
        raise InputError("input.too_large", size=size, limit=documents.MAX_CONTAINER_BYTES)
    try:
        extraction = documents.extract(path, fmt)
    except documents.DocumentError as exc:
        raise InputError(exc.code, **exc.params) from None
    validate_text(extraction.text)
    digest = None
    if os.path.isfile(path):
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        digest = h.hexdigest()
    return SourceText(text=extraction.text, kind=kind, name=os.path.basename(str(path).rstrip("/\\")),
                      file_bytes=size or None, file_sha256=digest, bom=False,
                      line_endings=detect_line_endings(extraction.text), document=extraction)


def load_file(path, kind: str = KIND_FILE) -> SourceText:
    from .documents import detect_format
    from .gdrive import is_google_shortcut, is_in_drive
    if is_google_shortcut(path):
        raise InputError("input.google_shortcut")
    fmt = detect_format(path)
    if fmt:
        source = load_document(path, fmt, kind)
        if is_in_drive(path):
            return replace(source, storage="google_drive_for_desktop")
        return source
    try:
        if os.path.isdir(path):
            raise InputError("input.not_a_file")
        with open(path, "rb") as source:
            data = source.read(MAX_BYTES + 1)
    except InputError:
        raise
    except OSError as exc:
        raise InputError("input.read_failed", reason=exc.strerror or type(exc).__name__) from None
    if len(data) > MAX_BYTES:
        raise InputError("input.too_large", size=f">{MAX_BYTES}", limit=MAX_BYTES)
    source = decode_bytes(data, kind, os.path.basename(str(path)))
    if kind == KIND_FILE and is_in_drive(path):
        return replace(source, storage="google_drive_for_desktop")
    return source


def from_text(text: str, kind: str = KIND_PASTE, name: Optional[str] = None,
              origin: Optional[SourceText] = None) -> SourceText:
    """Wrap text typed or pasted into the editor. origin keeps the file facts of an edited file."""
    validate_text(text)
    if origin is not None:
        return SourceText(text=text, kind=kind, name=origin.name, file_bytes=origin.file_bytes,
                          file_sha256=origin.file_sha256, bom=text.startswith("\ufeff"),
                          line_endings=detect_line_endings(text), storage=origin.storage,
                          network_used=origin.network_used)
    return SourceText(text=text, kind=kind, name=name, bom=text.startswith("\ufeff"),
                      line_endings=detect_line_endings(text), storage="none")


def from_google_doc(imported) -> SourceText:
    """Wrap a Google Docs export (documents.gdocs.ImportedDoc)."""
    validate_text(imported.extraction.text)
    return SourceText(text=imported.extraction.text, kind=KIND_FILE, name=imported.name,
                      file_bytes=len(imported.docx), file_sha256=hashlib.sha256(imported.docx).hexdigest(),
                      line_endings=detect_line_endings(imported.extraction.text),
                      storage="google_docs_export", document=imported.extraction, network_used=True)

KIND_CLEANED = "cleaned"
