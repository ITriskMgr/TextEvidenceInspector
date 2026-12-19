"""Apple Pages extraction: current IWA packages and Pages '09 XML packages.

IWA text lives in TSWP.StorageArchive messages (type 2001): field 1 is the
storage kind (0 body, 1 header, 2 footnote, 3 text box, 4 note, 5 table cell,
6 unclassified, 7 table of contents) and field 3 holds the text, with "\\n"
between paragraphs. Tracked changes and comment threads are not interpreted in
this version; the limitation is reported.
"""
from __future__ import annotations

import gzip
import os
import plistlib
import zipfile
from typing import Dict, List

from . import (DocumentError, Extraction, MetadataField, StructureItem, TextBuilder, media_items,
               open_zip, read_member, safe_xml)
from .aiterms import mentions_ai
from .iwa import IWAError, iter_objects, iwa_decompress, parse_message

EXTRACTOR = "pages-iwa-1"
STORAGE_TYPES = (2001, 2005)
KIND_PARTS = {0: "body", 1: "headers", 2: "footnotes", 3: "text_boxes", 4: "comments",
              5: "text_boxes", 6: "text_boxes", 7: "text_boxes"}


class _Package:
    """Uniform reader for a zipped package or an older directory bundle."""

    def __init__(self, path):
        self.dir = path if os.path.isdir(path) else None
        self.zip = None if self.dir else open_zip(path)

    def names(self) -> List[str]:
        if self.zip:
            return self.zip.namelist()
        out = []
        for root, _, files in os.walk(self.dir):
            for f in files:
                out.append(os.path.relpath(os.path.join(root, f), self.dir).replace(os.sep, "/"))
        return out

    def read(self, name: str):
        if self.zip:
            return read_member(self.zip, name)
        p = os.path.join(self.dir, *name.split("/"))
        if not os.path.isfile(p):
            return None
        with open(p, "rb") as f:
            return f.read()


def _plist_metadata(pkg: _Package, names: List[str]) -> List[MetadataField]:
    fields: List[MetadataField] = []
    for name in names:
        low = name.lower()
        if not low.endswith(".plist") or "metadata/" not in low and "buildversionhistory" not in low:
            continue
        data = pkg.read(name)
        if not data:
            continue
        try:
            value = plistlib.loads(data)
        except Exception:
            continue
        if isinstance(value, list):
            for i, v in enumerate(value):
                fields.append(MetadataField(name, f"[{i}]", str(v)))
        elif isinstance(value, dict):
            for k, v in sorted(value.items()):
                fields.append(MetadataField(name, str(k), str(v)))
    ident = pkg.read("Metadata/DocumentIdentifier")
    if ident:
        fields.append(MetadataField("Metadata/DocumentIdentifier", "identifier",
                                    ident.decode("utf-8", "replace").strip()))
    return fields


def _iwa(pkg: _Package, names: List[str]) -> Extraction:
    storages: Dict[str, List[str]] = {}
    message_counts: Dict[int, int] = {}
    for name in sorted(n for n in names if n.startswith("Index/") and n.endswith(".iwa")):
        data = pkg.read(name)
        if not data:
            continue
        try:
            stream = iwa_decompress(data)
            for _, mtype, payload in iter_objects(stream):
                message_counts[mtype] = message_counts.get(mtype, 0) + 1
                if mtype in STORAGE_TYPES:
                    msg = parse_message(payload)
                    text = "".join(t.decode("utf-8", "replace") for t in msg.get(3, []) if isinstance(t, bytes))
                    if text.strip():
                        kind = msg.get(1, [3])[0]
                        storages.setdefault(KIND_PARTS.get(kind, "text_boxes"), []).append(text)
        except IWAError:
            raise DocumentError("doc.malformed") from None
    builder = TextBuilder()
    for part in ("body", "headers", "footnotes", "text_boxes", "comments"):
        if part in storages:
            builder.begin(part)
            for text in storages[part]:
                builder.add(text.replace("￼", ""))
                if not text.endswith("\n"):
                    builder.add("\n")
            builder.end()
    items: List[StructureItem] = []
    authors_data = pkg.read("Index/AnnotationAuthorStorage.iwa")
    if authors_data:
        names_found = []
        for _, mtype, payload in iter_objects(iwa_decompress(authors_data)):
            if mtype != 213:  # author storage container itself
                msg = parse_message(payload)
                for v in msg.get(1, []):
                    if isinstance(v, bytes):
                        try:
                            names_found.append(v.decode("utf-8"))
                        except UnicodeDecodeError:
                            pass
        if names_found:
            items.append(StructureItem("doc.people", len(names_found),
                                       personal={"names": sorted(set(names_found))}, refs=(37, 38)))
    return Extraction("pages", EXTRACTOR, builder.text(), tuple(builder.parts), tuple(items), (),
                      ("pages_tracked_changes_not_interpreted", "pages_comments_not_interpreted",
                       "layout_not_inspected"))


def _pages09(pkg: _Package, names: List[str]) -> Extraction:
    name = "index.xml" if "index.xml" in names else "index.xml.gz"
    data = pkg.read(name)
    if name.endswith(".gz"):
        data = gzip.decompress(data)
    root = safe_xml(data)
    SF = "{http://developer.apple.com/namespaces/sf}"
    builder = TextBuilder()
    builder.begin("body")
    for body in root.iter(SF + "text-body"):
        for p in body.iter(SF + "p"):
            def inline(el):
                if el.text:
                    builder.add(el.text)
                for c in el:
                    t = c.tag.rsplit("}", 1)[-1]
                    if t == "tab":
                        builder.add("\t")
                    elif t in ("br", "crbr", "lnbr", "pgbr", "sctbr"):
                        builder.add("\n")
                    elif t not in ("p",):
                        inline(c)
                    if c.tail:
                        builder.add(c.tail)
            inline(p)
            builder.add("\n")
    builder.end()
    return Extraction("pages09", "pages09-xml-1", builder.text(), tuple(builder.parts), (), (),
                      ("pages_tracked_changes_not_interpreted", "pages_comments_not_interpreted",
                       "layout_not_inspected"))


def extract_pages(path) -> Extraction:
    try:
        pkg = _Package(path)
    except zipfile.BadZipFile:
        raise DocumentError("doc.not_a_package") from None
    names = pkg.names()
    if any(n.startswith("Index/") and n.endswith(".iwa") for n in names):
        ex = _iwa(pkg, names)
    elif "index.xml" in names or "index.xml.gz" in names:
        ex = _pages09(pkg, names)
    else:
        raise DocumentError("doc.unsupported")
    metadata = _plist_metadata(pkg, names)
    items = list(ex.items)
    history = [m.value for m in metadata if "buildversionhistory" in m.source.lower()]
    if history:
        items.append(StructureItem("doc.app_version_history", len(history),
                                   details={"entries": history}, refs=(40, 52)))
    ai_fields = [m for m in metadata if mentions_ai(m.name, m.value)]
    if ai_fields:
        items.append(StructureItem("doc.ai_metadata_mention", len(ai_fields),
                                   details={"fields": [f"{m.source}:{m.name}" for m in ai_fields]},
                                   personal={"values": [m.value for m in ai_fields]}, refs=(40,)))
    if pkg.zip is not None:
        items.extend(media_items(pkg.zip, ("Data/",)))
    return Extraction(ex.format, ex.extractor, ex.text, ex.parts, tuple(items), tuple(metadata),
                      ex.limitations)
