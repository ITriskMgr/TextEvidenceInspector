"""Locale-aware presentation helpers shared by the desktop UI and HTML reports."""
from __future__ import annotations

import unicodedata as ud
from typing import List

from .i18n import Translator
from .model import (COMPLETED, INSUFFICIENT_INPUT, M_DISCLOSURE, M_FORMAT, M_STRUCTURE, M_SYNTHID,
                    M_WORDPAIR, Finding, MethodRun)

VISIBLE_CATEGORIES = ("Cf", "Zs", "Zl", "Zp", "Cc", "Co", "Cn", "Mn")


def visible(text: str, keep_newlines: bool = True) -> str:
    """Render invisible, unusual and combining characters as ⟨U+XXXX⟩ so excerpts are unambiguous."""
    out = []
    for ch in text:
        if ch == "\n":
            out.append("\n" if keep_newlines else "⏎")
        elif ch == "\t":
            out.append("⇥")
        elif ch == "\r":
            out.append("␍")
        elif ch != " " and ud.category(ch) in VISIBLE_CATEGORIES:
            out.append(f"⟨U+{ord(ch):04X}⟩")
        else:
            out.append(ch)
    return "".join(out)


def method_name(t: Translator, method_id: str) -> str:
    return t(f"method.{method_id}")


def method_group(method_id: str) -> str:
    """Visual family of a method: observation, keyed or provider."""
    if method_id in (M_FORMAT, M_DISCLOSURE, M_STRUCTURE):
        return "observation"
    if method_id in (M_WORDPAIR, M_SYNTHID):
        return "keyed"
    return "provider"


def finding_title(t: Translator, f: Finding) -> str:
    base = t(f"finding.{f.code}")
    cp = f.details.get("code_point")
    if cp:
        friendly = t(f"charname.{cp}") if t.has(f"charname.{cp}") else f.details.get("name", "")
        return f"{friendly} ({cp})"
    return base


def finding_kind(t: Translator, f: Finding) -> str:
    return t(f"finding.{f.code}")


def finding_explanation(t: Translator, f: Finding) -> str:
    key = f"expl.{f.code}"
    return t(key) if t.has(key) else ""


def flag_text(t: Translator, flag: str) -> str:
    if flag.startswith("script:"):
        return t("flag.scripts", scripts=flag.split(":", 1)[1].capitalize())
    if flag.startswith("part:"):
        return t("flag.part", part=part_name(t, flag.split(":", 1)[1]))
    return t(f"flag.{flag}")


def part_name(t: Translator, name: str) -> str:
    return t(f"part.{name}")


def status_text(t: Translator, run: MethodRun) -> str:
    return t(f"status.{run.status}")


def outcome_text(t: Translator, run: MethodRun, findings_count: int = 0) -> str:
    if run.outcome:
        return t(f"outcome.{run.outcome}")
    if run.status == COMPLETED:
        if run.method_id == M_DISCLOSURE:
            return t("outcome.matches", count=findings_count)
        if run.method_id in (M_FORMAT, M_STRUCTURE):
            return t("outcome.observations", count=findings_count)
    return t("outcome.none") if run.kind == "provider_check" else "—"


def details_text(t: Translator, run: MethodRun) -> str:
    s, p = run.statistics, run.parameters
    parts: List[str] = []
    if run.method_id == M_WORDPAIR:
        if run.status == COMPLETED:
            parts.append(t("stat.wordpair", green=t.number(s["green_pairs"]), pairs=t.number(s["distinct_pairs"]),
                           bound=t.number(s["log10_tail_upper_bound"], 2), threshold=t.number(-3, 0),
                           minimum=t.number(p["minimum_pairs"])))
        elif run.status == INSUFFICIENT_INPUT:
            parts.append(t("reason.too_few_distinct_pairs", pairs=t.number(s.get("distinct_pairs", 0)),
                           minimum=t.number(p["minimum_pairs"])))
        if p.get("demo_key"):
            parts.append(t("stat.demo_key"))
        elif p.get("key_label"):
            parts.append(t("stat.key_label", label=p["key_label"]))
    elif run.method_id == M_SYNTHID and run.status == COMPLETED:
        parts.append(t("stat.synthid", p=f"{s['p_value']:.3g}", alpha=t.number(run.parameters["alpha"], 3)))
    elif run.method_id == M_STRUCTURE and run.status == COMPLETED:
        parts.append(t("stat.document", format=t(f"format.{s['format']}"),
                       parts=", ".join(part_name(t, x["name"]) for x in s["parts"])))
    if run.status != COMPLETED and run.reason and not parts:
        reason = run.reason
        if reason.startswith("error:"):
            parts.append(t("reason.error", error=reason.split(":", 1)[1]))
        else:
            parts.append(t(f"reason.{reason}", modules=", ".join(run.requirements),
                           items=", ".join(run.requirements)))
    return " · ".join(parts)


def detail_value_lines(t: Translator, f: Finding, include_personal: bool = True) -> List[str]:
    """Readable lines for non-occurrence details of a structure finding."""
    d = f.details
    lines: List[str] = []
    if "distinct_authors" in d:
        lines.append(t("detail.distinct_authors", count=d["distinct_authors"]))
    for key in ("by_type", "tags", "types"):
        if d.get(key):
            lines.append(t(f"detail.{key}", value=", ".join(f"{k}: {v}" for k, v in d[key].items())))
    if d.get("store_ids"):
        lines.append(t("detail.store_ids", value=", ".join(d["store_ids"])))
    if d.get("fields"):
        lines.append(t("detail.fields", value=", ".join(d["fields"])))
    if d.get("entries"):
        lines.append(t("detail.entries", value=" → ".join(d["entries"])))
    if "revision_count" in d:
        lines.append(t("detail.revision_count", count=d["revision_count"]))
    if "off_by_default" in d:
        lines.append(t("detail.off_by_default", count=d["off_by_default"]))
    if d.get("verified") is False:
        lines.append(t("detail.unverified"))
    personal = d.get("personal") or {}
    if include_personal and personal:
        for key, value in personal.items():
            if value:
                text = ", ".join(map(str, value)) if isinstance(value, (list, tuple)) else str(value)
                lines.append(t("detail.personal", label=t(f"personal.{key}"), value=text))
    return lines
