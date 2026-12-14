"""Bilingual disclosure and workflow-residue phrases (catalogue entries 30-33).

Patterns are applied in both languages whatever the interface language. Matching
runs on an NFC view of the text and offsets are mapped back to the original
code points. Quotation and negation are reported as context hints only.
"""
from __future__ import annotations

import re
from typing import List, Tuple

_A = "['’ʼ]"   # apostrophes

TOOLS = (
    r"(?:Chat\s?GPT|GPT-?\d+(?:\.\d+)?o?|OpenAI|Claude|Anthropic|Gemini|Bard|"
    r"(?:Microsoft\s+)?Copilot|Mistral|Le\s+Chat|Llama|DeepL(?:\s+Write)?|Grammarly|"
    r"Perplexity|DeepSeek|Qwen|"
    r"(?:an?\s+)?(?:generative\s+)?AI(?:\s+(?:tool|assistant|model|chatbot))?|"
    r"(?:an?\s+)?(?:large\s+)?language\s+model|artificial\s+intelligence|"
    r"l" + _A + r"\s?IA(?:\s+générative)?|une\s+IA(?:\s+générative)?|un\s+outil\s+d" + _A + r"\s?IA|"
    r"l" + _A + r"\s?intelligence\s+artificielle(?:\s+générative)?|un\s+(?:grand\s+)?modèle\s+de\s+langage)"
)

_EN_CREATE = r"(?:generated|written|drafted|created|produced|composed|authored)"
_EN_OPERATE = (r"(?:translated|proofread|edited|summari[sz]ed|rewritten|reworded|paraphrased|"
               r"polished|improved|revised|corrected|expanded|reformulated)")
_FR_CREATE = r"(?:généré|rédigé|écrit|créé|produit|composé)(?:e|s|es)?"
_FR_OPERATE = (r"(?:traduit|révisé|corrigé|résumé|reformulé|relu|amélioré|paraphrasé|"
               r"réécrit|développé|peaufiné)(?:e|s|es)?")
_BY_EN = r"(?:by|with|using|via|through|with\s+the\s+help\s+of)"
_BY_FR = r"(?:par|avec|grâce\s+à|à\s+l" + _A + r"aide\s+d(?:e\s+|" + _A + r")|au\s+moyen\s+d(?:e\s+|" + _A + r"))"

# (code, language, pattern, catalogue refs)
RULES: List[Tuple[str, str, str, Tuple[int, ...]]] = [
    ("disclosure.creation", "en", rf"\b{_EN_CREATE}\s+(?:in\s+part\s+|partly\s+|partially\s+)?{_BY_EN}\s+{TOOLS}", (30,)),
    ("disclosure.creation", "en", r"\bAI[-\s](?:generated|written|assisted|drafted)\b", (30,)),
    ("disclosure.creation", "fr", rf"\b{_FR_CREATE}\s+(?:en\s+partie\s+|partiellement\s+)?{_BY_FR}\s*{TOOLS}", (30,)),
    ("disclosure.creation", "fr", rf"\b(?:généré|rédigé|produit)(?:e|s|es)?\s+par\s+(?:l{_A}\s?)?IA\b", (30,)),
    ("disclosure.operation", "en", rf"\b{_EN_OPERATE}\s+{_BY_EN}\s+{TOOLS}", (31,)),
    ("disclosure.operation", "en", rf"\bI\s+used\s+{TOOLS}\s+to\b", (31,)),
    ("disclosure.operation", "fr", rf"\b{_FR_OPERATE}\s+{_BY_FR}\s*{TOOLS}", (31,)),
    ("disclosure.operation", "fr", rf"\bj{_A}\s?ai\s+utilisé\s+{TOOLS}\s+pour\b", (31,)),
    ("disclosure.self_reference", "en", r"\bas\s+an?\s+(?:AI|artificial\s+intelligence)(?:\s+(?:language\s+model|assistant|model))?\b", (32,)),
    ("disclosure.self_reference", "en", r"\bas\s+a\s+(?:large\s+)?language\s+model\b", (32,)),
    ("disclosure.self_reference", "en", r"\bI(?:\s+am|['’]m)\s+(?:just\s+)?an?\s+AI(?:\s+(?:language\s+model|assistant))?\b", (32,)),
    ("disclosure.self_reference", "en", r"\bmy\s+knowledge\s+cut-?off\b", (32,)),
    ("disclosure.self_reference", "fr", rf"\ben\s+tant\s+qu(?:e\s+|{_A}\s?)(?:(?:grand\s+)?modèle\s+de\s+langage|IA|intelligence\s+artificielle|assistant(?:\s+(?:virtuel|IA))?)\b", (32,)),
    ("disclosure.self_reference", "fr", r"\bje\s+suis\s+(?:une\s+IA|un\s+(?:grand\s+)?modèle\s+de\s+langage|un\s+assistant\s+(?:virtuel|IA))\b", (32,)),
    ("disclosure.transcript_label", "en", r"(?m)^\s*(?:User|Assistant|System|ChatGPT|Claude)\s*:", (33,)),
    ("disclosure.transcript_label", "fr", r"(?m)^\s*(?:Utilisateur|Assistant|Système)\s*:", (33,)),
]

COMPILED = [(code, lang, re.compile(pattern, re.IGNORECASE), refs) for code, lang, pattern, refs in RULES]

_NEGATION = re.compile(r"\b(?:not|never|no|without|n" + _A + r"t|isn|wasn|pas|jamais|aucun(?:e)?|sans|non|ni)\b",
                       re.IGNORECASE)
_OPEN_QUOTES = "«“„‹‘"
_CLOSE_QUOTES = "»”›’"


def context_flags(text: str, start: int, end: int) -> Tuple[str, ...]:
    flags = []
    window_start = max(0, start - 200)
    head = text[window_start:start]
    for stop in ".!?\n":
        cut = head.rfind(stop)
        if cut >= 0:
            head = head[cut + 1:]
    opens = sum(head.count(q) for q in _OPEN_QUOTES)
    closes = sum(head.count(q) for q in _CLOSE_QUOTES if q != "’")
    if opens > closes or head.count('"') % 2 == 1:
        flags.append("possible_quotation")
    before = text[max(0, start - 40):start]
    for stop in ".!?\n":
        cut = before.rfind(stop)
        if cut >= 0:
            before = before[cut + 1:]
    if _NEGATION.search(before):
        flags.append("negation_nearby")
    return tuple(flags)


def find(text: str, nfc_text: str, spans) -> List[Tuple[str, str, int, int, Tuple[int, ...]]]:
    """Return non-overlapping (code, language, start, end, refs) in original offsets."""
    raw = []
    for code, lang, pattern, refs in COMPILED:
        for m in pattern.finditer(nfc_text):
            if m.end() == m.start():
                continue
            if spans is None:
                s, e = m.start(), m.end()
            else:
                s, e = spans[m.start()][0], spans[m.end() - 1][1]
            raw.append((s, e, code, lang, refs))
    raw.sort(key=lambda r: (r[0], -(r[1] - r[0])))
    kept, last_end = [], -1
    for s, e, code, lang, refs in raw:
        if s >= last_end:
            kept.append((code, lang, s, e, refs))
            last_end = e
    return kept
