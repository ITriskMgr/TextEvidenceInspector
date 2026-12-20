"""Versioned JSON and self-contained HTML reports built from one AnalysisResult.

Both exports come from the same immutable result. By default they contain no
source text: counts, positions, hashes and method details only. With
include_excerpts=True they add short excerpts, the file name, document
metadata values and the names/dates of people found in document structure.
"""
from __future__ import annotations

import html
import json
from typing import Any, Dict, List, Optional

from . import APP_NAME, REPORT_SCHEMA, REPORT_SCHEMA_VERSION
from .i18n import Translator
from .model import AnalysisResult, Finding, M_STRUCTURE
from .present import (detail_value_lines, details_text, finding_explanation, finding_title, flag_text,
                      method_group, method_name, outcome_text, part_name, status_text, visible)

EXCERPTS_PER_FINDING = 20
CONTEXT = 40
TECHNICAL_METADATA = {"Application", "AppVersion", "TotalTime", "Template", "DocSecurity", "Pages",
                      "Words", "Characters", "Lines", "Paragraphs", "revision", "generator",
                      "editing-cycles", "editing-duration", "creation-date", "date", "created",
                      "modified", "fileFormatVersion",
                      # PDF: file facts and the Info dictionary's application and date fields
                      "pdf_version", "page_count", "Producer", "Creator", "CreationDate", "ModDate"}

DIGEST_SCOPE = ("UTF-8 encoding of the analyzed text exactly as analyzed, including any byte order "
                "mark and the original line endings")
OFFSETS = "zero-based Unicode code point offsets into the analyzed text; end exclusive"


def _identical(result: AnalysisResult) -> Optional[bool]:
    src = result.source
    if src.file_sha256 is None:
        return None
    return src.document is None and src.file_sha256 == result.text_sha256


def _excerpt(text: str, start: int, end: int) -> Dict[str, Any]:
    return {"start": start, "end": end, "text": text[start:end],
            "before": text[max(0, start - CONTEXT):start], "after": text[end:end + CONTEXT]}


def _metadata_entries(result: AnalysisResult, include_excerpts: bool) -> List[Dict[str, Any]]:
    doc = result.source.document
    if doc is None:
        return []
    out = []
    for m in doc.metadata:
        entry: Dict[str, Any] = {"source": m.source, "name": m.name, "personal": m.personal}
        base = m.name.split(":", 1)[0]
        if include_excerpts or (not m.personal and (base in TECHNICAL_METADATA or
                                                     m.name.startswith("statistic:") or
                                                     "buildversionhistory" in m.source.lower())):
            entry["value"] = m.value
        else:
            entry["value_included"] = False
        out.append(entry)
    return out


def build_json(result: AnalysisResult, include_excerpts: bool = False) -> Dict[str, Any]:
    src = result.source
    doc = src.document
    findings = []
    for f in result.findings:
        details = {k: v for k, v in f.details.items() if k != "personal"}
        if include_excerpts and f.details.get("personal"):
            details["personal"] = f.details["personal"]
        entry: Dict[str, Any] = {
            "id": f.finding_id, "method": f.method_id, "code": f.code, "count": f.count,
            "catalogue_refs": list(f.catalogue_refs),
            "occurrences": [{"start": o.start, "end": o.end, "flags": list(o.flags)} for o in f.occurrences],
            "occurrences_truncated": f.truncated, "details": details}
        if include_excerpts and f.occurrences:
            entry["excerpts"] = [_excerpt(result.text, o.start, o.end)
                                 for o in f.occurrences[:EXCERPTS_PER_FINDING]]
        findings.append(entry)
    methods = []
    for m in result.methods:
        entry = {"id": m.method_id, "version": m.method_version, "kind": m.kind, "status": m.status}
        if m.outcome:
            entry["outcome"] = m.outcome
        if m.statistics:
            entry["statistics"] = m.statistics
        if m.parameters:
            entry["parameters"] = m.parameters
        if m.reason:
            entry["reason"] = m.reason
        if m.requirements:
            entry["requirements"] = list(m.requirements)
        methods.append(entry)
    limitations = ["authorship_undetermined", "unmarked_text_may_be_generated",
                   "providers_not_checked", "observations_have_alternative_explanations"]
    if result.settings.get("wordpair_demo_key"):
        limitations.append("public_demo_key_matches_can_be_constructed")
    if doc is not None:
        limitations.extend(doc.limitations)
    else:
        limitations.append("plain_text_has_no_document_structure")
    return {
        "schema": REPORT_SCHEMA,
        "schema_version": REPORT_SCHEMA_VERSION,
        "application": {"name": APP_NAME, "version": result.app_version},
        "analysis_id": result.analysis_id,
        "generated_at": result.created_at.isoformat(timespec="seconds"),
        "input": {
            "kind": src.kind,
            "format": doc.format if doc is not None else "text",
            "storage": src.storage,
            "network_used": src.network_used,
            "file_name": src.name if include_excerpts else None,
            "file_name_included": bool(include_excerpts and src.name),
            "encoding": "utf-8",
            "analyzed_text_sha256": result.text_sha256,
            "analyzed_text_utf8_bytes": result.text_bytes,
            "code_points": result.code_points,
            "byte_order_mark": src.bom,
            "line_endings": src.line_endings,
            "original_file_sha256": src.file_sha256,
            "original_file_bytes": src.file_bytes,
            "analyzed_text_identical_to_file": _identical(result),
            "digest_scope": DIGEST_SCOPE,
            "offset_convention": OFFSETS,
            "document_parts": ([{"name": p.name, "start": p.start, "end": p.end} for p in doc.parts]
                               if doc is not None else []),
        },
        "settings": result.settings,
        "methods": methods,
        "findings": findings,
        "document_metadata": _metadata_entries(result, include_excerpts),
        "limitations": limitations,
        "excerpts_included": include_excerpts,
    }


def to_json_text(result: AnalysisResult, include_excerpts: bool = False) -> str:
    return json.dumps(build_json(result, include_excerpts), indent=2, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------- HTML

CSS = """
:root{--fg:#1d1d1f;--muted:#5b5b60;--bg:#fff;--line:#d9d9de;--accent:#0b5cad;--warn:#8a4b00;--soft:#f4f5f7;--obs:#2d7a2d}
@media (prefers-color-scheme:dark){:root{--fg:#ececf0;--muted:#a8a8b0;--bg:#16171a;--line:#33343a;--accent:#7cb4ff;--warn:#ffb35c;--soft:#202126;--obs:#5fce5f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,"Segoe UI",system-ui,sans-serif}
main{max-width:1040px;margin:0 auto;padding:24px 16px 64px}h1{font-size:1.6rem;margin:0 0 4px}h2{font-size:1.15rem;margin:32px 0 8px;border-bottom:1px solid var(--line);padding-bottom:4px}
.meta{color:var(--muted);font-size:.9rem}.box{background:var(--soft);border-left:4px solid var(--accent);padding:10px 14px;margin:12px 0}
.box.warn{border-color:var(--warn)}table{border-collapse:collapse;width:100%;margin:8px 0;font-size:.92rem}
th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}th{background:var(--soft)}
td.num{text-align:right;font-variant-numeric:tabular-nums}code,.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.88em;word-break:break-all}
.excerpt{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.85em;white-space:pre-wrap}.excerpt mark{background:#ffe08a;color:#000}
.m-observation td:first-child{border-left:4px solid var(--obs)}.m-keyed td:first-child{border-left:4px solid var(--warn)}.m-provider td:first-child{border-left:4px solid var(--muted)}
.wrap{overflow-x:auto}ul{padding-left:20px}
"""


def render_html(result: AnalysisResult, t: Translator, include_excerpts: bool = False) -> str:
    e = html.escape
    data = build_json(result, include_excerpts)
    src = result.source
    doc = src.document
    out: List[str] = []
    w = out.append
    lang = "fr-CA" if t.locale == "fr-CA" else "en"
    w(f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
      f'<meta name="viewport" content="width=device-width,initial-scale=1">'
      f'<title>{e(t("report.title"))}</title><style>{CSS}</style></head><body><main>')
    w(f"<h1>{e(t('report.title'))}</h1>")
    w(f'<p class="meta">{e(t("report.generated"))}{e(t.colon())} {e(t.datetime(result.created_at))} · '
      f'{e(t("report.application"))}{e(t.colon())} {e(APP_NAME)} {e(result.app_version)} · '
      f'{e(t("report.schema"))}{e(t.colon())} <code>{e(REPORT_SCHEMA)} {e(REPORT_SCHEMA_VERSION)}</code><br>'
      f'{e(t("report.analysis_id"))}{e(t.colon())} <code>{e(result.analysis_id)}</code></p>')

    w(f"<h2>{e(t('report.section.interpretation'))}</h2><div class='box'><ul>")
    for key in ("interp.authorship", "interp.unmarked", "interp.formatting", "interp.disclosure", "interp.scope"):
        w(f"<li>{e(t(key))}</li>")
    if result.settings.get("wordpair_demo_key"):
        w(f"<li>{e(t('interp.demo_key'))}</li>")
    for key in ("howtoread.observation", "howtoread.keyed", "howtoread.provider"):
        w(f"<li>{e(t(key))}</li>")
    w("</ul></div>")

    # Limitations come before the results so that they are read first.
    w(f"<h2>{e(t('report.section.limitations'))}</h2><div class='box warn'><ul>")
    for i in range(1, 5 if doc is not None else 6):
        w(f"<li>{e(t(f'report.limitations.{i}'))}</li>")
    if doc is not None:
        for code in doc.limitations:
            w(f"<li>{e(t(f'limitation.{code}'))}</li>")
    w("</ul></div>")

    w(f"<h2>{e(t('report.section.input'))}</h2><div class='wrap'><table>")

    def row(label, value, mono=False):
        cell = f"<code>{e(str(value))}</code>" if mono else e(str(value))
        w(f"<tr><th scope='row'>{e(label)}</th><td>{cell}</td></tr>")

    yes_no = lambda v: t("report.yes") if v else t("report.no")  # noqa: E731
    row(t("report.input.kind"), t(f"kind.{src.kind}"))
    row(t("report.input.format"), t(f"format.{data['input']['format']}"))
    row(t("report.input.storage"), t(f"storage.{src.storage}"))
    if src.network_used:
        row(t("report.input.network"), t("report.input.network.value"))
    row(t("report.input.name"), src.name if include_excerpts and src.name else
        (t("report.excluded") if src.name else t("report.not_applicable")))
    row(t("report.input.bytes"), t("report.bytes", bytes=t.number(result.text_bytes)))
    row(t("report.input.code_points"), t.number(result.code_points))
    row(t("report.input.text_sha"), result.text_sha256, mono=True)
    if src.file_sha256:
        row(t("report.input.file_sha"), src.file_sha256, mono=True)
        row(t("report.input.file_bytes"), t("report.bytes", bytes=t.number(src.file_bytes or 0)))
        row(t("report.input.matches_file"), yes_no(_identical(result)))
    row(t("report.input.bom"), yes_no(src.bom))
    row(t("report.input.line_endings"), t(f"le.{src.line_endings}"))
    if doc is not None:
        row(t("report.input.parts"), ", ".join(
            f"{part_name(t, p.name)} [{p.start}–{p.end}]" for p in doc.parts))
    row(t("report.input.offsets"), t("report.input.offsets.value"))
    w(f"</table></div><p class='meta'>{e(t('report.input.digest_scope'))}</p>")

    w(f"<h2>{e(t('report.section.coverage'))}</h2><div class='wrap'><table><tr>"
      f"<th>{e(t('col.method'))}</th><th>{e(t('col.status'))}</th><th>{e(t('col.outcome'))}</th>"
      f"<th>{e(t('col.details'))}</th></tr>")
    for m in result.methods:
        count = len(result.findings_for(m.method_id))
        w(f"<tr class='m-{method_group(m.method_id)}'><td>{e(method_name(t, m.method_id))}<br><code>{e(m.method_id)} · {e(m.method_version)}</code></td>"
          f"<td>{e(status_text(t, m))}</td><td>{e(outcome_text(t, m, count))}</td>"
          f"<td>{e(details_text(t, m))}</td></tr>")
    w(f"</table></div><p class='meta'>{e(t('coverage.note'))} {e(t('coverage.assumption'))}</p>")

    w(f"<h2>{e(t('report.section.findings'))}</h2>")
    if not result.findings:
        w(f"<p>{e(t('report.no_findings'))}</p>")
    for method in result.methods:
        group = result.findings_for(method.method_id)
        if not group:
            continue
        w(f"<h3>{e(method_name(t, method.method_id))}</h3><div class='wrap'><table><tr>"
          f"<th>{e(t('col.observation'))}</th><th>{e(t('col.count'))}</th>"
          f"<th>{e(t('col.positions'))}</th><th>{e(t('col.explanation'))}</th></tr>")
        for f in group:
            w(_finding_row(result, f, t, include_excerpts))
        w("</table></div>")

    if doc is not None and doc.metadata:
        w(f"<h2>{e(t('report.section.metadata'))}</h2><div class='wrap'><table><tr>"
          f"<th>{e(t('col.source'))}</th><th>{e(t('col.name'))}</th><th>{e(t('col.value'))}</th></tr>")
        for entry in data["document_metadata"]:
            value = entry.get("value")
            shown = e(value) if value is not None else f"<em>{e(t('report.excluded'))}</em>"
            w(f"<tr><td><code>{e(entry['source'])}</code></td><td>{e(entry['name'])}</td><td>{shown}</td></tr>")
        w("</table></div>")

    w(f"<h2>{e(t('report.section.privacy'))}</h2><div class='box warn'><p>{e(t('report.privacy'))}</p>")
    if include_excerpts:
        w(f"<p>{e(t('report.excerpts_included'))}</p>")
    w("</div></main></body></html>\n")
    return "".join(out)


def _finding_row(result: AnalysisResult, f: Finding, t: Translator, include_excerpts: bool) -> str:
    e = html.escape
    shown = f.occurrences[:12]
    positions = ", ".join(str(o.start) for o in shown)
    if f.count > len(shown) and shown:
        positions += f" ({t('report.positions_first', shown=t.number(len(shown)), total=t.number(f.count))})"
    flags = sorted({fl for o in f.occurrences for fl in o.flags})
    extra = [flag_text(t, fl) for fl in flags]
    if f.method_id == M_STRUCTURE:
        extra += detail_value_lines(t, f, include_personal=include_excerpts)
    if f.details.get("language"):
        extra.append(t("detail.language", language=f.details["language"]))
    if f.catalogue_refs:
        extra.append(t("detail.refs", refs=", ".join(map(str, f.catalogue_refs))))
    expl = e(finding_explanation(t, f))
    if extra:
        expl += "<br><span class='meta'>" + "<br>".join(e(x) for x in extra) + "</span>"
    if include_excerpts and f.occurrences:
        snippets = []
        for o in f.occurrences[:3]:
            before = visible(result.text[max(0, o.start - CONTEXT):o.start], keep_newlines=False)
            match = visible(result.text[o.start:o.end][:200], keep_newlines=False)
            after = visible(result.text[o.end:o.end + CONTEXT], keep_newlines=False)
            snippets.append(f"<div class='excerpt'>…{e(before)}<mark>{e(match)}</mark>{e(after)}…</div>")
        expl += "".join(snippets)
    return (f"<tr><td>{e(finding_title(t, f))}</td><td class='num'>{e(t.number(f.count))}</td>"
            f"<td class='mono'>{e(positions) or '—'}</td><td>{expl}</td></tr>")
