"""Code point inventory: invisible, typographic and unusual characters.

Every class here has ordinary uses (typography, emoji, multilingual text). The
inventory records where characters occur and adds neutral context hints; it
never treats a character as evidence of authorship.
"""
from __future__ import annotations

import re
import unicodedata as ud
from typing import Callable, Dict, List, Optional, Tuple

from .model import Cancelled

# Characters outside printable ASCII and ordinary whitespace are candidates.
CANDIDATES = re.compile(r"[^\t\n\r\x20-\x7e]")

BIDI = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A)) | {0x200E, 0x200F, 0x061C}

# class code -> catalogue entry numbers (TextEvidenceInspector_Marker_Catalogue.md)
CLASS_REFS = {
    "zero_width_space": (16,),
    "joiner": (17,),
    "word_joiner_bom": (18,),
    "space_variant": (19,),
    "soft_hyphen": (20,),
    "bidi_control": (21,),
    "variation_selector": (22,),
    "tag_character": (23,),
    "format_control": (16, 18),
    "line_separator": (27,),
    "control": (26,),
    "private_use": (26,),
    "replacement": (26,),
    "noncharacter": (26,),
}


def char_class(ch: str) -> Optional[str]:
    cp = ord(ch)
    if 0xFE00 <= cp <= 0xFE0F or 0xE0100 <= cp <= 0xE01EF:
        return "variation_selector"
    if cp == 0xFFFD:
        return "replacement"
    cat = ud.category(ch)
    if cat == "Cf":
        if cp == 0x200B:
            return "zero_width_space"
        if cp in (0x200C, 0x200D):
            return "joiner"
        if cp in (0x2060, 0xFEFF):
            return "word_joiner_bom"
        if cp == 0x00AD:
            return "soft_hyphen"
        if cp in BIDI:
            return "bidi_control"
        if 0xE0000 <= cp <= 0xE007F:
            return "tag_character"
        return "format_control"
    if cat == "Zs" and cp != 0x20:
        return "space_variant"
    if cat in ("Zl", "Zp"):
        return "line_separator"
    if cat in ("Cc", "Cs"):
        return "control"
    if cat == "Co":
        return "private_use"
    if cat == "Cn":
        return "noncharacter"
    return None


def _is_emoji(ch: str) -> bool:
    cp = ord(ch)
    return (0x1F000 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF or 0x2B00 <= cp <= 0x2BFF
            or cp in (0x00A9, 0x00AE, 0x203C, 0x2049, 0x2122, 0x2139, 0x3030, 0x303D))


_JOINING_SCRIPTS = ("ARABIC", "SYRIAC", "DEVANAGARI", "BENGALI", "GURMUKHI", "GUJARATI",
                    "ORIYA", "TAMIL", "TELUGU", "KANNADA", "MALAYALAM", "SINHALA", "MONGOLIAN",
                    "NKO", "PERSIAN", "KHMER", "MYANMAR")
_RTL = ("HEBREW", "ARABIC", "SYRIAC", "THAANA", "NKO")


def _name(ch: str) -> str:
    return ud.name(ch, "") if ch else ""


def _neighbours(text: str, i: int) -> Tuple[str, str]:
    return (text[i - 1] if i > 0 else "", text[i + 1] if i + 1 < len(text) else "")


def context_flags(text: str, i: int, cls: str) -> Tuple[str, ...]:
    """Neutral hints about common legitimate uses, computed from neighbours only."""
    ch = text[i]
    cp = ord(ch)
    before, after = _neighbours(text, i)
    flags = []
    if cp == 0xFEFF and i == 0:
        flags.append("initial_bom")
    if cls == "joiner":
        if _is_emoji(before) or _is_emoji(after) or before == "\ufe0f":
            flags.append("emoji_sequence")
        if any(s in _name(before) or s in _name(after) for s in _JOINING_SCRIPTS):
            flags.append("script_joining")
    if cls == "variation_selector":
        if _is_emoji(before):
            flags.append("emoji_presentation")
        elif "CJK" in _name(before):
            flags.append("ideographic_variant")
    if cls == "tag_character":
        # Emoji subdivision flags: U+1F3F4 followed by tags, ending with U+E007F
        j = i
        while j > 0 and 0xE0000 <= ord(text[j - 1]) <= 0xE007F:
            j -= 1
        if j > 0 and ord(text[j - 1]) == 0x1F3F4:
            flags.append("emoji_flag_sequence")
    if cls == "space_variant" and cp in (0x00A0, 0x202F):
        if (after and after in ":;!?»%$€") or before == "«":
            flags.append("french_typography")
        elif before.isdigit() and after.isdigit():
            flags.append("digit_grouping")
    if cls == "bidi_control":
        if any(s in _name(before) or s in _name(after) for s in _RTL):
            flags.append("rtl_script_context")
    if cls == "soft_hyphen" and before.isalpha() and after.isalpha():
        flags.append("within_word")
    return tuple(flags)


def iter_candidates(text: str, cancel: Callable[[], bool]):
    """Yield (offset, char, class) for each inventoried character."""
    for n, match in enumerate(CANDIDATES.finditer(text)):
        if n % 50_000 == 0 and cancel():
            raise Cancelled()
        ch = match.group()
        cls = char_class(ch)
        if cls:
            yield match.start(), ch, cls


def nfc_with_map(text: str) -> Tuple[str, Optional[List[Tuple[int, int]]]]:
    """NFC-normalize and map each output character to its source span.

    Normalization is applied to segments made of one starter followed by its
    combining marks. This covers the composed/decomposed Latin letters relevant
    to English and French matching; compositions between two starters (for
    example conjoining Hangul jamo) stay unmapped. Returns (text, None) when the
    input is already NFC so offsets are identical.
    """
    if ud.is_normalized("NFC", text):
        return text, None
    out: List[str] = []
    spans: List[Tuple[int, int]] = []
    i, n = 0, len(text)
    while i < n:
        j = i + 1
        while j < n and ud.combining(text[j]):
            j += 1
        segment = text[i:j]
        normal = ud.normalize("NFC", segment)
        out.append(normal)
        spans.extend([(i, j)] * len(normal))
        i = j
    return "".join(out), spans


def non_nfc_segments(text: str) -> List[Tuple[int, int]]:
    """Source spans whose NFC form differs (e.g. decomposed e + U+0301)."""
    if ud.is_normalized("NFC", text):
        return []
    result = []
    i, n = 0, len(text)
    while i < n:
        j = i + 1
        while j < n and ud.combining(text[j]):
            j += 1
        segment = text[i:j]
        if ud.normalize("NFC", segment) != segment:
            result.append((i, j))
        i = j
    return result


_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
_SCRIPT_PREFIXES = ("LATIN", "CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE", "COPTIC")


def _script(ch: str) -> Optional[str]:
    name = ud.name(ch, "")
    for prefix in _SCRIPT_PREFIXES:
        if name.startswith(prefix):
            return prefix
    return None


def mixed_script_words(text: str) -> List[Tuple[int, int, Tuple[str, ...]]]:
    """Words mixing Latin with Cyrillic, Greek or other lookalike scripts."""
    found = []
    for match in _WORD.finditer(text):
        word = match.group()
        if word.isascii():
            continue
        scripts = {s for s in map(_script, word) if s}
        if len(scripts) > 1:
            found.append((match.start(), match.end(), tuple(sorted(scripts))))
    return found


def describe(ch: str) -> Dict[str, str]:
    return {"code_point": f"U+{ord(ch):04X}", "name": ud.name(ch, "UNNAMED"),
            "category": ud.category(ch)}
