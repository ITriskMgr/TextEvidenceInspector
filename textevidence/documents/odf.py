"""OpenDocument text (.odt) extraction with tracked changes, annotations and metadata."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from . import (DocumentError, Extraction, MetadataField, StructureItem, TextBuilder, media_items,
               open_zip, read_member, safe_xml)
from .aiterms import mentions_ai

EXTRACTOR = "odf-1"
TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
STYLE = "{urn:oasis:names:tc:opendocument:xmlns:style:1.0}"
DC = "{http://purl.org/dc/elements/1.1/}"
META = "{urn:oasis:names:tc:opendocument:xmlns:meta:1.0}"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class _Walker:
    def __init__(self, builder: TextBuilder):
        self.b = builder
        self.notes: List[Tuple[str, object]] = []          # (footnote|endnote, element)
        self.annotations: List[object] = []
        self.annotation_start: Dict[str, int] = {}
        self.annotation_end: Dict[str, int] = {}
        self.change_start: Dict[str, int] = {}
        self.change_spans: Dict[str, Tuple[int, int]] = {}
        self.hidden: List[Tuple[int, int]] = []

    def walk(self, el) -> None:
        tag = el.tag
        b = self.b
        if tag in (TEXT + "p", TEXT + "h"):
            self._inline(el)
            b.add("\n")
            return
        if tag == TEXT + "tracked-changes":
            return
        if tag == OFFICE + "annotation":
            self._annotation(el)
            return
        for child in el:
            self.walk(child)

    def _annotation(self, el) -> None:
        self.annotations.append(el)
        name = el.get(OFFICE + "name")
        if name:
            self.annotation_start[name] = self.b.pos

    def _inline(self, el) -> None:
        b = self.b
        if el.text:
            b.add(el.text)
        for child in el:
            tag = child.tag
            if tag == TEXT + "s":
                b.add(" " * int(child.get(TEXT + "c", "1") or 1))
            elif tag == TEXT + "tab":
                b.add("\t")
            elif tag == TEXT + "line-break":
                b.add("\n")
            elif tag == TEXT + "soft-page-break":
                pass
            elif tag == TEXT + "note":
                self.notes.append((child.get(TEXT + "note-class", "footnote"), child))
            elif tag == OFFICE + "annotation":
                self._annotation(child)
            elif tag == OFFICE + "annotation-end":
                name = child.get(OFFICE + "name")
                if name:
                    self.annotation_end[name] = b.pos
            elif tag == TEXT + "change-start":
                self.change_start[child.get(TEXT + "change-id", "")] = b.pos
            elif tag == TEXT + "change-end":
                cid = child.get(TEXT + "change-id", "")
                if cid in self.change_start:
                    self.change_spans[cid] = (self.change_start[cid], b.pos)
            elif tag == TEXT + "change":
                cid = child.get(TEXT + "change-id", "")
                self.change_spans[cid] = (b.pos, b.pos)
            elif tag in (TEXT + "hidden-text", TEXT + "hidden-paragraph"):
                start = b.pos
                b.add(child.get(TEXT + "string-value", "") or "")
                self._inline(child)
                if b.pos > start:
                    self.hidden.append((start, b.pos))
            elif tag in (TEXT + "p", TEXT + "h"):
                self._inline(child)
                b.add("\n")
            elif _local(tag) in ("frame", "text-box", "list", "list-item", "section", "table",
                                 "table-row", "table-cell"):
                self.walk(child)
            else:
                self._inline(child)
            if child.tail:
                b.add(child.tail)


def _changes(root) -> Dict[str, Tuple[str, str, str, Optional[object]]]:
    """change id -> (kind, creator, date, deleted-content element)."""
    out = {}
    for region in root.iter(TEXT + "changed-region"):
        cid = region.get(TEXT + "id") or region.get("{http://www.w3.org/XML/1998/namespace}id") or ""
        for kind_el in region:
            kind = _local(kind_el.tag)
            info = kind_el.find(OFFICE + "change-info")
            creator = date = ""
            if info is not None:
                c = info.find(DC + "creator")
                d = info.find(DC + "date")
                creator = (c.text or "") if c is not None else ""
                date = (d.text or "") if d is not None else ""
            out[cid] = (kind, creator, date, kind_el if kind == "deletion" else None)
    return out


def _metadata(z) -> List[MetadataField]:
    data = read_member(z, "meta.xml")
    fields: List[MetadataField] = []
    if not data:
        return fields
    meta = safe_xml(data).find(OFFICE + "meta")
    if meta is None:
        return fields
    personal = {"initial-creator", "creator", "printed-by"}
    for el in meta:
        name = _local(el.tag)
        if name == "document-statistic":
            for k, v in el.attrib.items():
                fields.append(MetadataField("meta.xml", f"statistic:{_local(k)}", v))
        elif name == "user-defined":
            fields.append(MetadataField("meta.xml", f"user-defined:{el.get(META + 'name', '?')}",
                                        (el.text or "").strip()))
        else:
            value = (el.text or "").strip()
            if value:
                fields.append(MetadataField("meta.xml", name, value, name in personal))
    return fields


def extract_odt(path) -> Extraction:
    z = open_zip(path)
    data = read_member(z, "content.xml")
    if data is None:
        raise DocumentError("doc.missing_part")
    root = safe_xml(data)
    body = root.find(OFFICE + "body")
    office_text = body.find(OFFICE + "text") if body is not None else None
    if office_text is None:
        raise DocumentError("doc.unsupported")
    builder = TextBuilder()
    walker = _Walker(builder)
    builder.begin("body")
    walker.walk(office_text)
    builder.end()

    styles = read_member(z, "styles.xml")
    if styles:
        sroot = safe_xml(styles)
        for kind, name in (("header", "headers"), ("footer", "footers")):
            elements = [e for e in sroot.iter(STYLE + kind)] + [e for e in sroot.iter(STYLE + kind + "-left")]
            if any(len(e) for e in elements):
                builder.begin(name)
                for e in elements:
                    walker.walk(e)
                builder.end()

    for note_class, name in (("footnote", "footnotes"), ("endnote", "endnotes")):
        notes = [n for c, n in walker.notes if c == note_class]
        if notes:
            builder.begin(name)
            for n in notes:
                nb = n.find(TEXT + "note-body")
                if nb is not None:
                    walker.walk(nb)
            builder.end()

    comment_spans, comment_authors = [], []
    if walker.annotations:
        builder.begin("comments")
        for a in walker.annotations:
            start = builder.pos
            for child in a:
                if child.tag in (TEXT + "p", TEXT + "h", TEXT + "list"):
                    walker.walk(child)
            comment_spans.append((start, builder.pos))
            c = a.find(DC + "creator")
            if c is not None and c.text:
                comment_authors.append(c.text)
        builder.end()

    changes = _changes(root)
    deletion_spans = []
    deletions = [(cid, v) for cid, v in changes.items() if v[0] == "deletion" and v[3] is not None]
    if deletions:
        builder.begin("tracked_deletions")
        for cid, (_, _, _, el) in deletions:
            start = builder.pos
            for child in el:
                if child.tag != OFFICE + "change-info":
                    walker.walk(child)
            deletion_spans.append((start, builder.pos))
        builder.end()

    items: List[StructureItem] = []
    ins = [(walker.change_spans[cid], v) for cid, v in changes.items()
           if v[0] == "insertion" and cid in walker.change_spans]
    if ins:
        items.append(StructureItem("doc.tracked_insertion", len(ins), tuple(s for s, _ in ins),
                                   details={"distinct_authors": len({v[1] for _, v in ins if v[1]})},
                                   personal={"authors": sorted({v[1] for _, v in ins if v[1]})},
                                   refs=(37, 55)))
    if deletions:
        items.append(StructureItem("doc.tracked_deletion", len(deletions), tuple(deletion_spans),
                                   details={"distinct_authors": len({v[1] for _, v in deletions if v[1]})},
                                   personal={"authors": sorted({v[1] for _, v in deletions if v[1]})},
                                   refs=(37,)))
    fmt = sum(1 for v in changes.values() if v[0] == "format-change")
    if fmt:
        items.append(StructureItem("doc.tracked_formatting", fmt, refs=(37,)))
    if root.find(f".//{TEXT}tracked-changes[@{TEXT}track-changes='true']") is not None:
        items.append(StructureItem("doc.track_changes_enabled", 1, refs=(37,)))
    if comment_spans:
        items.append(StructureItem("doc.comment", len(comment_spans), tuple(comment_spans),
                                   details={"distinct_authors": len(set(comment_authors))},
                                   personal={"authors": sorted(set(comment_authors))}, refs=(38,)))
        anchors = tuple((s, walker.annotation_end.get(n, s)) for n, s in walker.annotation_start.items())
        if anchors:
            items.append(StructureItem("doc.comment_anchor", len(anchors), anchors, refs=(38,)))
    if walker.hidden:
        items.append(StructureItem("doc.hidden_text", len(walker.hidden), tuple(walker.hidden), refs=(39,)))
    fields = sum(1 for _ in root.iter(TEXT + "user-field-get")) + sum(1 for _ in root.iter(TEXT + "variable-get"))
    if fields:
        items.append(StructureItem("doc.field_code", fields, refs=(39,)))
    metadata = _metadata(z)
    ai_fields = [m for m in metadata if mentions_ai(m.name, m.value)]
    if ai_fields:
        items.append(StructureItem("doc.ai_metadata_mention", len(ai_fields),
                                   details={"fields": [f"{m.source}:{m.name}" for m in ai_fields]},
                                   personal={"values": [m.value for m in ai_fields if m.value]},
                                   refs=(40,)))
    items.extend(media_items(z, ("Pictures/", "Objects/")))
    return Extraction("odt", EXTRACTOR, builder.text(), tuple(builder.parts), tuple(items),
                      tuple(metadata), ("layout_not_inspected", "style_hidden_text_not_inspected"))
