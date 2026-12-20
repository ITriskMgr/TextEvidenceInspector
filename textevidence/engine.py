"""Desktop analysis engine. Pure Python, no GUI or machine-learning imports.

analyze() works on an immutable AnalysisRequest and returns an immutable
AnalysisResult. A cancel callable is polled during long loops.
"""
from __future__ import annotations

import hashlib
import importlib.util
import math
import unicodedata as ud
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import APP_VERSION, chars, disclosures
from .inputs import SourceText, validate_text
from .legacy import WORDS, green
from .model import (COMPLETED, FAILED, INSUFFICIENT_INPUT, KIND_KEYED_TEST,
                    KIND_OBSERVATION, KIND_PROVIDER, M_DISCLOSURE, M_FORMAT, M_STRUCTURE, M_PROVIDER_ANTHROPIC,
                    M_PROVIDER_GOOGLE, M_PROVIDER_OPENAI, M_SYNTHID, M_WORDPAIR,
                    MAX_STORED_OCCURRENCES, SIGNAL_DETECTED, THRESHOLD_NOT_REACHED, UNAVAILABLE,
                    UNTESTED, AnalysisResult, Cancelled, Finding, MethodRun, Occurrence)

WORDPAIR_VERSION = "WordPair-HMAC-v1"
WORDPAIR_MIN_PAIRS = 40
WORDPAIR_ALPHA = 0.001
FORMAT_VERSION = "unicode-inventory-1"
DISCLOSURE_VERSION = "disclosure-phrases-1"
STRUCTURE_VERSION = "document-structure-1"
SYNTHID_VERSION = "synthid-text-frequentist-adapter-0 (experimental)"
SYNTHID_MODULES = ("torch", "transformers", "synthid_text")


@dataclass(frozen=True)
class AnalysisRequest:
    source: SourceText
    key: Optional[str] = None             # never stored in results, reports or logs
    key_label: Optional[str] = None       # user-assigned, non-secret
    demo_key: bool = False                # key is the public classroom key
    synthid_bundle: Optional[str] = None  # local directory; only its existence is reported
    run_synthid: bool = False


def _never() -> bool:
    return False


def _check(cancel: Callable[[], bool]) -> None:
    if cancel():
        raise Cancelled()


# ---------------------------------------------------------------- format inventory

def _format_findings(text: str, cancel) -> Tuple[MethodRun, List[Finding]]:
    by_cp: Dict[str, dict] = {}
    for offset, ch, cls in chars.iter_candidates(text, cancel):
        row = by_cp.get(ch)
        if row is None:
            row = by_cp[ch] = dict(cls=cls, count=0, occ=[], flags={})
        row["count"] += 1
        flags = chars.context_flags(text, offset, cls)
        for f in flags:
            row["flags"][f] = row["flags"].get(f, 0) + 1
        if len(row["occ"]) < MAX_STORED_OCCURRENCES:
            row["occ"].append(Occurrence(offset, offset + 1, flags))
    _check(cancel)
    findings: List[Finding] = []
    for ch, row in sorted(by_cp.items(), key=lambda kv: (kv[1]["occ"][0].start)):
        details = chars.describe(ch)
        details["class"] = row["cls"]
        details["context_counts"] = dict(sorted(row["flags"].items()))
        findings.append(Finding("", M_FORMAT, f"char.{row['cls']}", row["count"], tuple(row["occ"]),
                                row["count"] > len(row["occ"]), chars.CLASS_REFS.get(row["cls"], ()),
                                details))
    segments = chars.non_nfc_segments(text)
    if segments:
        occ = tuple(Occurrence(s, e) for s, e in segments[:MAX_STORED_OCCURRENCES])
        findings.append(Finding("", M_FORMAT, "normalization.not_nfc", len(segments), occ,
                                len(segments) > len(occ), (24,), {}))
    _check(cancel)
    mixed = chars.mixed_script_words(text)
    if mixed:
        occ = tuple(Occurrence(s, e, tuple(f"script:{x.lower()}" for x in scripts))
                    for s, e, scripts in mixed[:MAX_STORED_OCCURRENCES])
        findings.append(Finding("", M_FORMAT, "script.mixed_word", len(mixed), occ,
                                len(mixed) > len(occ), (25,), {}))
    run = MethodRun(M_FORMAT, FORMAT_VERSION, KIND_OBSERVATION, COMPLETED,
                    statistics={"observation_types": len(findings),
                                "occurrences": sum(f.count for f in findings)})
    return run, findings


# ---------------------------------------------------------------- document structure

def _structure_findings(source) -> Tuple[MethodRun, List[Finding]]:
    doc = source.document
    if doc is None:
        return MethodRun(M_STRUCTURE, STRUCTURE_VERSION, KIND_OBSERVATION, UNTESTED,
                         reason="plain_text_input"), []
    findings = []
    for item in doc.items:
        occ = tuple(Occurrence(s, max(e, s)) for s, e in item.spans[:MAX_STORED_OCCURRENCES])
        details = dict(item.details)
        if item.personal:
            details["personal"] = dict(item.personal)
        findings.append(Finding("", M_STRUCTURE, item.code, item.count, occ,
                                len(item.spans) > len(occ), item.refs, details))
    parts = [{"name": p.name, "start": p.start, "end": p.end} for p in doc.parts]
    run = MethodRun(M_STRUCTURE, STRUCTURE_VERSION, KIND_OBSERVATION, COMPLETED,
                    statistics={"format": doc.format, "parts": parts,
                                "structure_items": len(doc.items),
                                "metadata_fields": len(doc.metadata)},
                    parameters={"extractor": doc.extractor, "limitations": list(doc.limitations)})
    return run, findings


def _tag_parts(findings: List[Finding], source) -> List[Finding]:
    doc = source.document
    if doc is None or not doc.parts:
        return findings
    out = []
    for f in findings:
        occ = []
        for o in f.occurrences:
            part = doc.part_at(o.start)
            occ.append(Occurrence(o.start, o.end, o.flags + ((f"part:{part}",) if part else ())))
        out.append(Finding(f.finding_id, f.method_id, f.code, f.count, tuple(occ), f.truncated,
                           f.catalogue_refs, f.details))
    return out


# ---------------------------------------------------------------- disclosures

def _disclosure_findings(text: str, nfc_text: str, spans, cancel) -> Tuple[MethodRun, List[Finding]]:
    _check(cancel)
    findings = []
    for code, lang, start, end, refs in disclosures.find(text, nfc_text, spans):
        flags = disclosures.context_flags(text, start, end)
        findings.append(Finding("", M_DISCLOSURE, code, 1, (Occurrence(start, end, flags),), False,
                                refs, {"language": lang}))
    run = MethodRun(M_DISCLOSURE, DISCLOSURE_VERSION, KIND_OBSERVATION, COMPLETED,
                    statistics={"matches": len(findings)},
                    parameters={"languages": ["en", "fr"], "normalization": "NFC",
                                "case_insensitive": True})
    return run, findings


# ---------------------------------------------------------------- WordPair keyed test

def _wordpair(nfc_text: str, request: AnalysisRequest, cancel) -> MethodRun:
    params = {"scheme": WORDPAIR_VERSION, "minimum_pairs": WORDPAIR_MIN_PAIRS,
              "alpha": WORDPAIR_ALPHA, "normalization": "NFC+casefold",
              "pair_deduplication": True}
    if not request.key:
        return MethodRun(M_WORDPAIR, WORDPAIR_VERSION, KIND_KEYED_TEST, UNTESTED,
                         parameters=params, reason="no_key")
    params["key_label"] = request.key_label or None
    params["demo_key"] = bool(request.demo_key)
    words = WORDS.findall(nfc_text.casefold())
    pairs = set(zip(words, words[1:]))
    n = len(pairs)
    hits = 0
    for i, (a, b) in enumerate(pairs):
        if i % 20_000 == 0:
            _check(cancel)
        hits += green(a, b, request.key)
    stats = {"distinct_pairs": n, "green_pairs": hits}
    if n < WORDPAIR_MIN_PAIRS:
        return MethodRun(M_WORDPAIR, WORDPAIR_VERSION, KIND_KEYED_TEST, INSUFFICIENT_INPUT,
                         statistics=stats, parameters=params, reason="too_few_distinct_pairs")
    log_bound = -2 * max(0, hits - n / 2) ** 2 / n
    stats["log10_tail_upper_bound"] = log_bound / math.log(10)
    stats["statistic_type"] = "one_sided_hoeffding_upper_bound"
    outcome = SIGNAL_DETECTED if log_bound <= math.log(WORDPAIR_ALPHA) else THRESHOLD_NOT_REACHED
    return MethodRun(M_WORDPAIR, WORDPAIR_VERSION, KIND_KEYED_TEST, COMPLETED, outcome=outcome,
                     statistics=stats, parameters=params)


# ---------------------------------------------------------------- SynthID (optional)

def synthid_missing_modules() -> Tuple[str, ...]:
    missing = []
    for name in SYNTHID_MODULES:
        try:
            if importlib.util.find_spec(name) is None:
                missing.append(name)
        except (ImportError, ValueError):
            missing.append(name)
    return tuple(missing)


def _synthid(text: str, request: AnalysisRequest) -> MethodRun:
    params = {"alpha": WORDPAIR_ALPHA, "device": "cpu"}
    if not request.run_synthid:
        return MethodRun(M_SYNTHID, SYNTHID_VERSION, KIND_KEYED_TEST, UNTESTED, parameters=params,
                         reason="not_requested")
    missing = synthid_missing_modules()
    if missing:
        return MethodRun(M_SYNTHID, SYNTHID_VERSION, KIND_KEYED_TEST, UNAVAILABLE, parameters=params,
                         reason="missing_dependencies", requirements=missing)
    bundle = Path(request.synthid_bundle or "")
    needed = [p for p in ("watermark.json", "tokenizer") if not (bundle / p).exists()]
    if not request.synthid_bundle or needed:
        return MethodRun(M_SYNTHID, SYNTHID_VERSION, KIND_KEYED_TEST, UNAVAILABLE, parameters=params,
                         reason="bundle_incomplete", requirements=tuple(needed or ["bundle"]))
    from .legacy import synthid_test
    try:
        raw = synthid_test(text, str(bundle))
    except Exception as exc:  # optional detector failure must not discard base findings
        return MethodRun(M_SYNTHID, SYNTHID_VERSION, KIND_KEYED_TEST, FAILED, parameters=params,
                         reason=f"error:{type(exc).__name__}")
    status = raw.get("status")
    if status in ("insufficient tokens", "no scoreable positions"):
        return MethodRun(M_SYNTHID, SYNTHID_VERSION, KIND_KEYED_TEST, INSUFFICIENT_INPUT,
                         parameters=params, reason=status.replace(" ", "_"))
    p = raw.get("p_value")
    outcome = SIGNAL_DETECTED if status == "signal detected" else THRESHOLD_NOT_REACHED
    return MethodRun(M_SYNTHID, SYNTHID_VERSION, KIND_KEYED_TEST, COMPLETED, outcome=outcome,
                     statistics={"p_value": p, "statistic_type": "frequentist_p_value"},
                     parameters=params)


# ---------------------------------------------------------------- providers

def _providers() -> List[MethodRun]:
    return [MethodRun(m, "none", KIND_PROVIDER, UNTESTED, reason="not_available_in_release")
            for m in (M_PROVIDER_OPENAI, M_PROVIDER_ANTHROPIC, M_PROVIDER_GOOGLE)]


# ---------------------------------------------------------------- entry point

def analyze(request: AnalysisRequest, cancel: Callable[[], bool] = _never,
            now: Optional[datetime] = None) -> AnalysisResult:
    text = request.source.text
    raw = validate_text(text)
    _check(cancel)
    nfc_text, spans = chars.nfc_with_map(text)
    doc_run, doc = _structure_findings(request.source)
    fmt_run, fmt = _format_findings(text, cancel)
    dis_run, dis = _disclosure_findings(text, nfc_text, spans, cancel)
    wp_run = _wordpair(ud.normalize("NFC", text), request, cancel)
    _check(cancel)
    sid_run = _synthid(text, request)
    findings = []
    for n, f in enumerate(_tag_parts(doc + fmt + dis, request.source), 1):
        findings.append(Finding(f"F{n}", f.method_id, f.code, f.count, f.occurrences, f.truncated,
                                f.catalogue_refs, f.details))
    settings = {"wordpair_requested": bool(request.key),
                "wordpair_key_label": (request.key_label or None) if request.key else None,
                "wordpair_demo_key": bool(request.demo_key) if request.key else False,
                "synthid_requested": bool(request.run_synthid)}
    return AnalysisResult(
        analysis_id=uuid.uuid4().hex,
        created_at=(now or datetime.now().astimezone()),
        app_version=APP_VERSION,
        source=request.source,
        text_sha256=hashlib.sha256(raw).hexdigest(),
        text_bytes=len(raw),
        code_points=len(text),
        methods=tuple([doc_run, fmt_run, dis_run, wp_run, sid_run] + _providers()),
        findings=tuple(findings),
        settings=settings,
    )

