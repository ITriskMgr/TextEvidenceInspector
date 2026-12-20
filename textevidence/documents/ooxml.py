"""Word (.docx) extraction: text by part plus revision, comment, hidden-text and metadata evidence."""
from __future__ import annotations

import posixpath
from typing import Dict, List, Optional, Tuple

from . import (DocumentError, Extraction, MetadataField, StructureItem, TextBuilder, media_items,
               open_zip, read_member, safe_xml)
from .aiterms import mentions_ai

EXTRACTOR = "ooxml-1"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

SKIP = {"pPr", "rPr", "sectPr", "tblPr", "trPr", "tcPr", "tblGrid", "sdtPr", "sdtEndPr",
        "fldChar", "proofErr", "bookmarkStart", "bookmarkEnd", "lastRenderedPageBreak",
        "footnoteRef", "endnoteRef", "annotationRef", "separator", "continuationSeparator",
        "commentReference", "footnoteReference", "endnoteReference", "permStart", "permEnd"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _attr(el, name: str) -> Optional[str]:
    return el.get(W + name)


def _on(el) -> bool:
    return el is not None and (_attr(el, "val") or "true").lower() not in ("0", "false", "off")


class _Walker:
    def __init__(self, builder: TextBuilder):
        self.b = builder
        self.insertions: List[Tuple[int, int, str, str]] = []
        self.deletions: List[Tuple[str, str, str]] = []
        self.hidden: List[Tuple[int, int]] = []
        self.comment_start: Dict[str, int] = {}
        self.comment_end: Dict[str, int] = {}
        self.controls: Dict[str, int] = {}
        self.fields: Dict[str, int] = {}
        self._del: Optional[List[str]] = None

    def walk(self, el) -> None:
        tag = _local(el.tag)
        if el.tag.startswith(MC):
            if tag == "AlternateContent":
                choice = next((c for c in el if _local(c.tag) == "Choice"), None)
                target = choice if choice is not None else next(
                    (c for c in el if _local(c.tag) == "Fallback"), None)
                if target is not None:
                    for child in target:
                        self.walk(child)
            return
        if not el.tag.startswith(W):
            for child in el:
                self.walk(child)
            return
        if tag in SKIP:
            return
        b = self.b
        if tag == "p":
            for child in el:
                self.walk(child)
            if self._del is not None:
                self._del.append("\n")
            else:
                b.add("\n")
        elif tag == "r":
            rpr = el.find(W + "rPr")
            hidden = rpr is not None and _on(rpr.find(W + "vanish"))
            start = b.pos
            for child in el:
                self.walk(child)
            if hidden and b.pos > start:
                self.hidden.append((start, b.pos))
        elif tag in ("t", "delText"):
            text = el.text or ""
            if self._del is not None:
                self._del.append(text)
            elif tag == "t":
                b.add(text)
        elif tag in ("tab", "ptab"):
            self._emit("\t")
        elif tag in ("br", "cr"):
            self._emit("\n")
        elif tag == "noBreakHyphen":
            self._emit("‑")
        elif tag == "softHyphen":
            self._emit("\u00ad")
        elif tag == "sym":
            try:
                self._emit(chr(int(_attr(el, "char") or "", 16)))
            except ValueError:
                pass
        elif tag in ("instrText", "delInstrText"):
            word = (el.text or "").strip().split(" ")[0].upper()
            if word:
                self.fields[word] = self.fields.get(word, 0) + 1
        elif tag == "fldSimple":
            word = (_attr(el, "instr") or "").strip().split(" ")[0].upper()
            if word:
                self.fields[word] = self.fields.get(word, 0) + 1
            for child in el:
                self.walk(child)
        elif tag in ("ins", "moveTo"):
            start = b.pos
            for child in el:
                self.walk(child)
            if b.pos > start:
                self.insertions.append((start, b.pos, _attr(el, "author") or "", _attr(el, "date") or ""))
        elif tag in ("del", "moveFrom"):
            outer = self._del
            self._del = []
            for child in el:
                self.walk(child)
            text = "".join(self._del)
            self._del = outer
            if text:
                self.deletions.append((text, _attr(el, "author") or "", _attr(el, "date") or ""))
        elif tag == "commentRangeStart":
            self.comment_start[_attr(el, "id") or ""] = b.pos
        elif tag == "commentRangeEnd":
            self.comment_end[_attr(el, "id") or ""] = b.pos
        elif tag == "sdt":
            props = el.find(W + "sdtPr")
            label = "untagged"
            if props is not None:
                t = props.find(W + "tag")
                a = props.find(W + "alias")
                label = (_attr(t, "val") if t is not None else None) or \
                        (_attr(a, "val") if a is not None else None) or "untagged"
            self.controls[label] = self.controls.get(label, 0) + 1
            content = el.find(W + "sdtContent")
            if content is not None:
                for child in content:
                    self.walk(child)
        else:
            for child in el:
                self.walk(child)

    def _emit(self, s: str) -> None:
        if self._del is not None:
            self._del.append(s)
        else:
            self.b.add(s)


def _date_range(values) -> List[str]:
    dates = sorted({v for v in values if v})
    return dates if len(dates) <= 2 else [dates[0], dates[-1]]


def _rels(z, part: str) -> Dict[str, Tuple[str, str]]:
    """Map relationship id -> (type suffix, target path) for a part."""
    folder, name = posixpath.split(part)
    data = read_member(z, posixpath.join(folder, "_rels", name + ".rels"))
    out: Dict[str, Tuple[str, str]] = {}
    if not data:
        return out
    for rel in safe_xml(data):
        if rel.get("TargetMode") == "External":
            continue
        target = posixpath.normpath(posixpath.join(folder, rel.get("Target", "")))
        out[rel.get("Id", "")] = (rel.get("Type", "").rsplit("/", 1)[-1], target.lstrip("/"))
    return out


def _main_part(z) -> str:
    for _, (kind, target) in _rels(z, "").items():
        if kind == "officeDocument":
            return target
    return "word/document.xml"


def _metadata(z) -> List[MetadataField]:
    fields: List[MetadataField] = []
    personal = {"creator", "lastModifiedBy", "Company", "Manager"}
    for source in ("docProps/core.xml", "docProps/app.xml"):
        data = read_member(z, source)
        if not data:
            continue
        for el in safe_xml(data):
            name = _local(el.tag)
            if name in ("HeadingPairs", "TitlesOfParts", "HLinks", "DigSig"):
                continue
            value = (el.text or "").strip()
            if value:
                fields.append(MetadataField(source, name, value, name in personal))
    data = read_member(z, "docProps/custom.xml")
    if data:
        for prop in safe_xml(data):
            value = " ".join((c.text or "").strip() for c in prop)
            fields.append(MetadataField("docProps/custom.xml", prop.get("name", "?"), value, False))
    return fields


def extract_docx(path) -> Extraction:
    z = open_zip(path)
    main = _main_part(z)
    data = read_member(z, main)
    if data is None:
        raise DocumentError("doc.missing_part")
    rels = _rels(z, main)
    builder = TextBuilder()
    walker = _Walker(builder)

    builder.begin("body")
    body = safe_xml(data).find(W + "body")
    if body is not None:
        walker.walk(body)
    builder.end()

    def parts_of(kind: str) -> List[str]:
        return sorted({t for _, (k, t) in rels.items() if k == kind})

    for kind, name in (("header", "headers"), ("footer", "footers")):
        targets = parts_of(kind)
        if targets:
            builder.begin(name)
            for target in targets:
                xml = read_member(z, target)
                if xml:
                    walker.walk(safe_xml(xml))
            builder.end()

    for kind, name, element in (("footnotes", "footnotes", "footnote"), ("endnotes", "endnotes", "endnote")):
        for target in parts_of(kind) or [f"word/{kind}.xml"]:
            xml = read_member(z, target)
            if not xml:
                continue
            notes = [n for n in safe_xml(xml).iter(W + element)
                     if (_attr(n, "type") or "normal") == "normal"]
            if notes:
                builder.begin(name)
                for note in notes:
                    walker.walk(note)
                builder.end()

    comments: List[Tuple[int, int, str, str, str]] = []
    for target in parts_of("comments") or ["word/comments.xml"]:
        xml = read_member(z, target)
        if not xml:
            continue
        nodes = list(safe_xml(xml).iter(W + "comment"))
        if nodes:
            builder.begin("comments")
            for c in nodes:
                start = builder.pos
                for child in c:
                    walker.walk(child)
                comments.append((start, builder.pos, _attr(c, "id") or "", _attr(c, "author") or "",
                                 _attr(c, "date") or ""))
            builder.end()

    deletion_spans: List[Tuple[int, int]] = []
    if walker.deletions:
        builder.begin("tracked_deletions")
        for text, _, _ in walker.deletions:
            start = builder.pos
            builder.add(text if text.endswith("\n") else text + "\n")
            deletion_spans.append((start, builder.pos - 1 if builder.pos > start else start))
        builder.end()

    items: List[StructureItem] = []

    def people(entries):
        authors = sorted({a for a in entries if a})
        return authors

    if walker.insertions:
        items.append(StructureItem(
            "doc.tracked_insertion", len(walker.insertions),
            tuple((s, e) for s, e, _, _ in walker.insertions),
            details={"distinct_authors": len(people(a for _, _, a, _ in walker.insertions))},
            personal={"authors": people(a for _, _, a, _ in walker.insertions),
                      "dates": _date_range(d for _, _, _, d in walker.insertions)},
            refs=(37, 55)))
    if walker.deletions:
        items.append(StructureItem(
            "doc.tracked_deletion", len(walker.deletions), tuple(deletion_spans),
            details={"distinct_authors": len(people(a for _, a, _ in walker.deletions))},
            personal={"authors": people(a for _, a, _ in walker.deletions)}, refs=(37,)))
    root = safe_xml(data)
    fmt_changes = sum(1 for _ in root.iter(W + "rPrChange")) + sum(1 for _ in root.iter(W + "pPrChange"))
    if fmt_changes:
        items.append(StructureItem("doc.tracked_formatting", fmt_changes, refs=(37,)))
    if comments:
        anchors = tuple((walker.comment_start[i], walker.comment_end.get(i, walker.comment_start[i]))
                        for _, _, i, _, _ in comments if i in walker.comment_start)
        items.append(StructureItem(
            "doc.comment", len(comments), tuple((s, e) for s, e, _, _, _ in comments),
            details={"distinct_authors": len(people(a for _, _, _, a, _ in comments))},
            personal={"authors": people(a for _, _, _, a, _ in comments)}, refs=(38,)))
        if anchors:
            items.append(StructureItem("doc.comment_anchor", len(anchors), anchors, refs=(38,)))
    if walker.hidden:
        items.append(StructureItem("doc.hidden_text", len(walker.hidden), tuple(walker.hidden), refs=(39,)))
    if walker.controls:
        items.append(StructureItem("doc.content_control", sum(walker.controls.values()),
                                   details={"tags": dict(sorted(walker.controls.items()))}, refs=(39,)))
    if walker.fields:
        items.append(StructureItem("doc.field_code", sum(walker.fields.values()),
                                   details={"types": dict(sorted(walker.fields.items()))}, refs=(39,)))

    settings = read_member(z, "word/settings.xml")
    if settings:
        sroot = safe_xml(settings)
        rsids = sroot.find(W + "rsids")
        if rsids is not None and len(rsids):
            items.append(StructureItem("doc.revision_save_ids", len(rsids), refs=(52,)))
        if _on(sroot.find(W + "trackRevisions")) if sroot.find(W + "trackRevisions") is not None else False:
            items.append(StructureItem("doc.track_changes_enabled", 1, refs=(37,)))

    people_xml = read_member(z, "word/people.xml")
    if people_xml:
        names = sorted({p.get("{http://schemas.microsoft.com/office/word/2012/wordml}author", "")
                        for p in safe_xml(people_xml)} - {""})
        if names:
            items.append(StructureItem("doc.people", len(names), personal={"names": names}, refs=(37, 38)))

    extensions = [n for n in z.namelist() if n.startswith("word/webextensions/webextension")]
    if extensions:
        ids = []
        for n in extensions:
            xml = read_member(z, n)
            if xml:
                for el in safe_xml(xml).iter():
                    if _local(el.tag) == "reference" and el.get("id"):
                        ids.append(el.get("id"))
        items.append(StructureItem("doc.web_extension", len(extensions),
                                   details={"store_ids": sorted(set(ids))}, refs=(40,)))
    custom_xml = [n for n in z.namelist() if n.startswith("customXml/item") and n.endswith(".xml")
                  and "Props" not in n]
    if custom_xml:
        items.append(StructureItem("doc.custom_xml", len(custom_xml), refs=(40,)))

    metadata = _metadata(z)
    ai_fields = [m for m in metadata if mentions_ai(m.name, m.value)]
    for n in extensions + custom_xml:
        raw = read_member(z, n) or b""
        if mentions_ai(raw.decode("utf-8", "replace")):
            ai_fields.append(MetadataField(n, "content", "", False))
    if ai_fields:
        items.append(StructureItem("doc.ai_metadata_mention", len(ai_fields),
                                   details={"fields": [f"{m.source}:{m.name}" for m in ai_fields]},
                                   personal={"values": [m.value for m in ai_fields if m.value]},
                                   refs=(40,)))
    items.extend(media_items(z, ("word/media/", "word/embeddings/")))
    return Extraction("docx", EXTRACTOR, builder.text(), tuple(builder.parts), tuple(items),
                      tuple(metadata), ("layout_not_inspected", "macros_not_inspected"))
