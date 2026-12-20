"""Text and structure extraction from word-processing documents (offline, stdlib only).

Supported: Word (.docx, .docm, .dotx), OpenDocument text (.odt, .ott), Apple Pages
(.pages, both the current IWA format and Pages '09 XML), PDF (text layer only,
see pdf.py), and Google Docs exported as .docx by gdocs.py.

The analyzed text is assembled from document parts in a fixed order (body,
headers, footers, footnotes, endnotes, comments, tracked deletions). Every part
records its span in the analyzed text, so a finding can be attributed to the
part it came from. No labels are inserted into the text. Structure items
(tracked changes, comments, hidden text, metadata, embedded media) are
reported separately with spans when they map to analyzed text.
"""
from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

MAX_CONTAINER_BYTES = 100 * 1024 * 1024
MAX_MEMBER_BYTES = 60 * 1024 * 1024
MAX_MEMBERS = 20_000

DOCUMENT_SUFFIXES = {".docx": "docx", ".docm": "docx", ".dotx": "docx", ".dotm": "docx",
                     ".odt": "odt", ".ott": "odt", ".pages": "pages", ".pdf": "pdf"}

PART_ORDER = ("body", "headers", "footers", "footnotes", "endnotes", "text_boxes", "comments",
              "tracked_deletions")


class DocumentError(ValueError):
    def __init__(self, code: str, **params):
        self.code = code
        self.params = params
        super().__init__(code)


@dataclass(frozen=True)
class Part:
    name: str
    start: int
    end: int


@dataclass(frozen=True)
class StructureItem:
    code: str                                   # e.g. "doc.tracked_insertion"
    count: int
    spans: Tuple[Tuple[int, int], ...] = ()     # offsets into the analyzed text, if any
    details: Dict[str, Any] = field(default_factory=dict)       # non-identifying details
    personal: Dict[str, Any] = field(default_factory=dict)      # names, dates of people: opt-in only
    refs: Tuple[int, ...] = ()                  # catalogue entries


@dataclass(frozen=True)
class MetadataField:
    source: str            # e.g. "docProps/core.xml"
    name: str
    value: str
    personal: bool = False


@dataclass(frozen=True)
class Extraction:
    format: str                                 # docx | odt | pages | pages09 | gdoc | pdf
    extractor: str                              # extractor id and version
    text: str
    parts: Tuple[Part, ...]
    items: Tuple[StructureItem, ...]
    metadata: Tuple[MetadataField, ...]
    limitations: Tuple[str, ...] = ()           # stable codes

    def part_at(self, offset: int) -> Optional[str]:
        for p in self.parts:
            if p.start <= offset < p.end:
                return p.name
        return None


class TextBuilder:
    """Accumulates text part by part and hands out offsets for spans."""

    def __init__(self):
        self.chunks: List[str] = []
        self.length = 0
        self.parts: List[Part] = []
        self._part: Optional[Tuple[str, int]] = None

    def add(self, text: str) -> None:
        if text:
            self.chunks.append(text)
            self.length += len(text)

    @property
    def pos(self) -> int:
        return self.length

    def tail(self, n: int = 1) -> str:
        out = "".join(self.chunks[-4:])
        return out[-n:] if out else ""

    def begin(self, name: str) -> None:
        if self.length and not self.tail(2) == "\n\n":
            self.add("\n" if self.tail() == "\n" else "\n\n")
        self._part = (name, self.length)

    def end(self) -> None:
        if self._part:
            name, start = self._part
            if self.length > start:
                self.parts.append(Part(name, start, self.length))
            self._part = None

    def text(self) -> str:
        return "".join(self.chunks)


def open_zip(path) -> zipfile.ZipFile:
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise DocumentError("doc.not_a_package") from None
    except OSError as exc:
        raise DocumentError("doc.read_failed", reason=exc.strerror or type(exc).__name__) from None
    infos = z.infolist()
    if len(infos) > MAX_MEMBERS:
        raise DocumentError("doc.too_complex")
    if sum(i.file_size for i in infos) > 4 * MAX_CONTAINER_BYTES:
        raise DocumentError("doc.too_large")
    return z


def read_member(z: zipfile.ZipFile, name: str) -> Optional[bytes]:
    try:
        info = z.getinfo(name)
    except KeyError:
        return None
    if info.file_size > MAX_MEMBER_BYTES:
        raise DocumentError("doc.too_large")
    data = z.read(info)
    return data


def safe_xml(data: bytes):
    """Parse XML that must not contain a DTD (blocks entity expansion attacks)."""
    import xml.etree.ElementTree as ET
    head = data[:2048].lower()
    if b"<!doctype" in head or b"<!entity" in data.lower():
        raise DocumentError("doc.unsafe_xml")
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        raise DocumentError("doc.malformed") from None


def media_items(z: zipfile.ZipFile, prefixes: Tuple[str, ...]) -> List[StructureItem]:
    """Embedded media inventory, with a byte-level hint of C2PA content credentials."""
    kinds: Dict[str, int] = {}
    credential = 0
    for info in z.infolist():
        if not info.filename.startswith(prefixes) or info.is_dir():
            continue
        ext = info.filename.rsplit(".", 1)[-1].lower() if "." in info.filename else "?"
        kinds[ext] = kinds.get(ext, 0) + 1
        if info.file_size <= MAX_MEMBER_BYTES:
            blob = z.read(info)
            if b"c2pa" in blob or b"jumb" in blob:
                credential += 1
    items = []
    if kinds:
        items.append(StructureItem("doc.embedded_media", sum(kinds.values()),
                                   details={"by_type": dict(sorted(kinds.items()))}, refs=(3, 50)))
    if credential:
        items.append(StructureItem("doc.media_credential_marker", credential,
                                   details={"verified": False}, refs=(1, 50)))
    return items


def detect_format(path) -> Optional[str]:
    import os
    suffix = os.path.splitext(str(path))[1].lower()
    if suffix in DOCUMENT_SUFFIXES:
        return DOCUMENT_SUFFIXES[suffix]
    if os.path.isdir(path) and suffix == ".pages":
        return "pages"
    return None


def extract(path, fmt: Optional[str] = None) -> Extraction:
    fmt = fmt or detect_format(path)
    if fmt == "docx":
        from .ooxml import extract_docx
        return extract_docx(path)
    if fmt == "odt":
        from .odf import extract_odt
        return extract_odt(path)
    if fmt == "pages":
        from .pages import extract_pages
        return extract_pages(path)
    if fmt == "pdf":
        from .pdf import extract_pdf
        return extract_pdf(path)
    raise DocumentError("doc.unsupported")
