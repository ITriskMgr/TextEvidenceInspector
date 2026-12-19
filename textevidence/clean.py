"""Sanitized copies of a passage, with a complete change log.

Scope (security and privacy hygiene):
  * invisible and control characters used for text smuggling or display tricks
    (zero-width characters, Unicode tags, bidirectional overrides and isolates,
    stray variation selectors, soft hyphens, C0/C1 controls, byte order marks);
  * lookalike letters inside mixed-script words (e.g. Cyrillic "а" in "pаypal");
  * unusual spaces and Unicode normalization (NFC);
  * document parts that carry personal or review information (comments,
    tracked deletions, headers, footers, notes) when cleaning a document's text.

Out of scope by design: removing or rewording disclosure statements, assistant
self-references or other statements about how a text was produced, and any
attempt to defeat statistical watermarks. The cleaner never edits the original;
it returns a new text plus a log with before/after digests.

Legitimate uses are preserved by default: joiners inside emoji sequences and
joining scripts, tag characters inside emoji flags, variation selectors after
emoji or ideographs, and nonbreaking spaces used by French typography or digit
grouping.
"""
from __future__ import annotations

import hashlib
import unicodedata as ud
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from . import APP_VERSION, chars

CLEANER_VERSION = "clean-1"
MAX_LOGGED_CHANGES = 2000

# Cyrillic and Greek letters that are visually identical to Latin ones.
CONFUSABLES = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j",
    "ѕ": "s", "ԁ": "d", "һ": "h", "ӏ": "l", "ԛ": "q", "ԝ": "w", "ɡ": "g",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C",
    "Т": "T", "У": "Y", "Х": "X", "І": "I", "Ј": "J", "Ѕ": "S", "Ԁ": "D", "Һ": "H", "Ԛ": "Q", "Ԝ": "W",
    "α": "a", "ο": "o", "ν": "v", "ι": "i", "κ": "k", "ρ": "p", "τ": "t", "υ": "u", "χ": "x",
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N",
    "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X",
}

BIDI_EMBEDDING = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))
BIDI_MARKS = {0x200E, 0x200F, 0x061C}


@dataclass(frozen=True)
class CleanOptions:
    invisible: bool = True            # zero-width, word joiner, interior BOM, other Cf
    tags: bool = True                 # Unicode tag characters outside emoji flags
    bidi: bool = True                 # embeddings, overrides and isolates
    bidi_marks: bool = False          # LRM / RLM / ALM marks (often legitimate)
    soft_hyphens: bool = True
    controls: bool = True             # C0/C1 controls other than tab and line breaks
    variation_selectors: bool = True  # only stray ones
    private_use: bool = False
    homoglyphs: bool = True           # only inside mixed-script words
    spaces: bool = True               # unusual spaces -> U+0020 (French and digit spacing kept)
    french_spaces: bool = False       # also replace French typographic nonbreaking spaces
    nfc: bool = True
    line_endings: bool = False        # CRLF / CR -> LF
    body_only: bool = True            # documents: keep the body part only


@dataclass(frozen=True)
class Change:
    action: str
    offset: int                       # offset in the ORIGINAL text
    original: str                     # code point label, e.g. "U+200B"
    replacement: str                  # code point label or "" when removed


@dataclass
class CleanResult:
    text: str
    counts: Dict[str, int]
    changes: List[Change]
    truncated: bool
    original_sha256: str
    cleaned_sha256: str
    options: CleanOptions
    removed_parts: Tuple[str, ...] = ()
    created_at: datetime = field(default_factory=lambda: datetime.now().astimezone())

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    def log(self, include_positions: bool = True) -> dict:
        return {
            "schema": "text-evidence-inspector.cleaning-log", "schema_version": "1.0",
            "application": {"version": APP_VERSION, "cleaner": CLEANER_VERSION},
            "created_at": self.created_at.isoformat(timespec="seconds"),
            "original_text_sha256": self.original_sha256,
            "cleaned_text_sha256": self.cleaned_sha256,
            "options": asdict(self.options),
            "removed_document_parts": list(self.removed_parts),
            "counts": dict(sorted(self.counts.items())),
            "changes": ([asdict(c) for c in self.changes] if include_positions else []),
            "changes_truncated": self.truncated,
            "offset_convention": "zero-based Unicode code point offsets into the original text",
            "scope_note": "Disclosure statements and other statements about how the text was "
                          "produced are never removed. Statistical watermarks are not affected.",
        }


def _label(ch: str) -> str:
    return f"U+{ord(ch):04X}" if ch else ""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _decide(text: str, i: int, ch: str, cls: Optional[str], opt: CleanOptions) -> Optional[Tuple[str, str]]:
    """Return (action, replacement) for a character that should change, else None."""
    cp = ord(ch)
    if cls is None:
        return None
    flags = chars.context_flags(text, i, cls)
    if cls == "joiner":
        if opt.invisible and not ({"emoji_sequence", "script_joining"} & set(flags)):
            return "invisible", ""
        return None
    if cls == "zero_width_space" and opt.invisible:
        return "invisible", ""
    if cls == "word_joiner_bom" and opt.invisible:
        return ("byte_order_mark" if "initial_bom" in flags else "invisible"), ""
    if cls == "format_control" and opt.invisible:
        return "invisible", ""
    if cls == "tag_character" and opt.tags and "emoji_flag_sequence" not in flags:
        return "tag_character", ""
    if cls == "bidi_control":
        if cp in BIDI_EMBEDDING and opt.bidi:
            return "bidi_control", ""
        if cp in BIDI_MARKS and opt.bidi_marks:
            return "bidi_mark", ""
        return None
    if cls == "soft_hyphen" and opt.soft_hyphens:
        return "soft_hyphen", ""
    if cls == "control" and opt.controls:
        return "control", ""
    if cls == "variation_selector" and opt.variation_selectors:
        if not ({"emoji_presentation", "ideographic_variant"} & set(flags)):
            return "variation_selector", ""
        return None
    if cls == "private_use" and opt.private_use:
        return "private_use", ""
    if cls == "space_variant" and opt.spaces:
        if cp in (0x00A0, 0x202F) and not opt.french_spaces and (
                {"french_typography", "digit_grouping"} & set(flags)):
            return None
        return "space", " "
    if cls == "line_separator" and opt.spaces:
        return "space", "\n"
    return None


def clean_text(text: str, options: CleanOptions = CleanOptions(),
               removed_parts: Tuple[str, ...] = ()) -> CleanResult:
    counts: Dict[str, int] = {}
    changes: List[Change] = []
    truncated = False

    def record(action, offset, original, replacement):
        nonlocal truncated
        counts[action] = counts.get(action, 0) + 1
        if len(changes) < MAX_LOGGED_CHANGES:
            changes.append(Change(action, offset, _label(original), _label(replacement)))
        else:
            truncated = True

    homoglyph_offsets = {}
    if options.homoglyphs:
        for start, end, _ in chars.mixed_script_words(text):
            word = text[start:end]
            latin = sum(1 for c in word if ud.name(c, "").startswith("LATIN"))
            for k, c in enumerate(word):
                if c in CONFUSABLES and latin:
                    homoglyph_offsets[start + k] = CONFUSABLES[c]

    out: List[str] = []
    i, n = 0, len(text)
    last = 0
    for m in chars.CANDIDATES.finditer(text):
        i = m.start()
        ch = m.group()
        out.append(text[last:i])
        last = i + 1
        if i in homoglyph_offsets:
            rep = homoglyph_offsets[i]
            record("homoglyph", i, ch, rep)
            out.append(rep)
            continue
        decision = _decide(text, i, ch, chars.char_class(ch), options)
        if decision is None:
            out.append(ch)
        else:
            action, rep = decision
            record(action, i, ch, rep[:1])
            out.append(rep)
    out.append(text[last:])
    cleaned = "".join(out)
    if options.line_endings and "\r" in cleaned:
        crlf = cleaned.count("\r\n")
        cr = cleaned.count("\r") - crlf
        cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
        if crlf:
            counts["line_ending"] = counts.get("line_ending", 0) + crlf
        if cr:
            counts["line_ending"] = counts.get("line_ending", 0) + cr
    if options.nfc and not ud.is_normalized("NFC", cleaned):
        segments = len(chars.non_nfc_segments(cleaned))
        cleaned = ud.normalize("NFC", cleaned)
        counts["normalization"] = segments
    return CleanResult(cleaned, counts, changes, truncated, _sha(text), _sha(cleaned), options,
                       tuple(removed_parts))


def clean_source(source, options: CleanOptions = CleanOptions()) -> CleanResult:
    """Clean a SourceText. For documents with body_only, other parts are dropped first."""
    text = source.text
    removed: Tuple[str, ...] = ()
    doc = getattr(source, "document", None)
    if doc is not None and options.body_only:
        body = [p for p in doc.parts if p.name == "body"]
        removed = tuple(sorted({p.name for p in doc.parts if p.name != "body"}))
        if body:
            text_body = text[body[0].start:body[0].end]
            result = clean_text(text_body, options, removed)
            # report the original digest of the full analyzed text, not only the body
            result.original_sha256 = _sha(text)
            if body[0].start:
                result.changes = [Change(c.action, c.offset + body[0].start, c.original, c.replacement)
                                  for c in result.changes]
            return result
    return clean_text(text, options, removed)
