"""Immutable analysis result types and stable status codes.

Codes here are locale independent. Presentation layers translate them through
the catalogs in textevidence/locales.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from .inputs import SourceText

# Execution states
COMPLETED = "completed"
UNTESTED = "untested"
UNAVAILABLE = "unavailable"
INSUFFICIENT_INPUT = "insufficient_input"
FAILED = "failed"
CANCELLED = "cancelled"
STATUSES = (COMPLETED, UNTESTED, UNAVAILABLE, INSUFFICIENT_INPUT, FAILED, CANCELLED)

# Outcomes of a completed keyed test
SIGNAL_DETECTED = "signal_detected"
THRESHOLD_NOT_REACHED = "threshold_not_reached"

# Method kinds
KIND_OBSERVATION = "observation"
KIND_KEYED_TEST = "keyed_test"
KIND_PROVIDER = "provider_check"

# Method identifiers
M_STRUCTURE = "document.structure"
M_FORMAT = "format.unicode-inventory"
M_DISCLOSURE = "disclosure.phrases"
M_WORDPAIR = "keyed.wordpair-hmac"
M_SYNTHID = "keyed.synthid-text"
M_PROVIDER_OPENAI = "provider.openai"
M_PROVIDER_ANTHROPIC = "provider.anthropic"
M_PROVIDER_GOOGLE = "provider.google"

MAX_STORED_OCCURRENCES = 10_000


class Cancelled(Exception):
    """Raised inside an analysis when its cancel callable returns True."""


@dataclass(frozen=True)
class Occurrence:
    start: int                      # zero-based code point offset, inclusive
    end: int                        # exclusive
    flags: Tuple[str, ...] = ()     # context hints such as "french_typography"


@dataclass(frozen=True)
class Finding:
    finding_id: str
    method_id: str
    code: str                       # e.g. "char.space_variant", "disclosure.creation"
    count: int                      # total occurrences, even when storage is truncated
    occurrences: Tuple[Occurrence, ...]
    truncated: bool
    catalogue_refs: Tuple[int, ...] = ()
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MethodRun:
    method_id: str
    method_version: str
    kind: str
    status: str
    outcome: Optional[str] = None
    statistics: Dict[str, Any] = field(default_factory=dict)   # only values actually computed
    parameters: Dict[str, Any] = field(default_factory=dict)
    reason: Optional[str] = None                               # stable code explaining status
    requirements: Tuple[str, ...] = ()


@dataclass(frozen=True)
class AnalysisResult:
    analysis_id: str
    created_at: datetime            # timezone aware
    app_version: str
    source: SourceText
    text_sha256: str
    text_bytes: int
    code_points: int
    methods: Tuple[MethodRun, ...]
    findings: Tuple[Finding, ...]
    settings: Dict[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return self.source.text

    def method(self, method_id: str) -> Optional[MethodRun]:
        return next((m for m in self.methods if m.method_id == method_id), None)

    def findings_for(self, method_id: str) -> Tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.method_id == method_id)
