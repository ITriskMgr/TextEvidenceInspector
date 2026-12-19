"""Legacy 0.1.0 analysis engine, kept verbatim for CLI and report compatibility.

Do not change behaviour here: tests/test_legacy_cli.py compares output
byte for byte with tests/golden/. New work belongs in engine.py.
"""
import argparse
import hashlib
import hmac
import json
import math
from pathlib import Path
import re
import unicodedata as ud

VERSION = "0.1.0"
MAX_BYTES = 2_000_000
DEMO_KEY = "public-classroom-example"
WORDS = re.compile(r"[^\W_]+", re.UNICODE)
DISCLOSURES = re.compile(
    r"\b(as an AI language model|generated (?:by|with) (?:ChatGPT|Claude|Gemini)|"
    r"written (?:by|with) ChatGPT|en tant que modèle de langage|"
    r"(?:généré[e]?|rédigé[e]?) (?:par|avec) (?:ChatGPT|Claude|Gemini))\b", re.I)


def read_text(path):
    with open(path, "rb") as source:
        data = source.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Text exceeds 2 MB.")
    return data.decode("utf-8")


def green(previous, current, key):
    pair = (previous + "\0" + current).encode()
    return hmac.digest(key.encode(), pair, "sha256")[0] < 128


def lab_test(words, key):
    pairs = set(zip(words, words[1:]))
    n = len(pairs)
    hits = sum(green(a, b, key) for a, b in pairs)
    result = dict(scheme="WordPair-HMAC-v1 (research example)", unique_pairs=n,
                  green_pairs=hits, minimum_pairs=40, alpha=0.001)
    if n < 40:
        return dict(result, status="insufficient distinct pairs")
    # Hoeffding upper bound for independent fair bits on distinct pairs.
    log_bound = -2 * max(0, hits - n / 2) ** 2 / n
    return dict(result, log10_null_tail_upper_bound=log_bound / math.log(10),
                status="signal detected" if log_bound <= math.log(0.001)
                else "threshold not reached")


def analyze(text, key=None):
    raw = text.encode("utf-8")
    if len(raw) > MAX_BYTES or not text.strip():
        raise ValueError("Provide nonempty text up to 2 MB.")
    words = WORDS.findall(ud.normalize("NFC", text).casefold())
    counts = {}
    for offset, ch in enumerate(text):
        if ud.category(ch) == "Cf" or ch in "\u00a0\u202f":
            label = f"U+{ord(ch):04X} {ud.name(ch, 'UNNAMED')}"
            row = counts.setdefault(label, dict(count=0, first_offsets=[]))
            row["count"] += 1
            if len(row["first_offsets"]) < 8:
                row["first_offsets"].append(offset)
    hits = []
    total = 0
    for hit in DISCLOSURES.finditer(text):
        total += 1
        if len(hits) < 20:
            hits.append(dict(phrase=hit.group(), offset=hit.start()))
    return dict(version=VERSION, text_sha256=hashlib.sha256(raw).hexdigest(),
                word_units=len(words), format_observations=counts,
                disclosure_matches=hits, disclosure_count=total,
                interpretation="Formatting has ordinary editorial and linguistic uses. "
                "Disclosure phrases may be quoted. Authorship is undetermined.",
                production_detectors={s: "untested" for s in
                                      ("OpenAI textGrain", "Claude", "Gemini")},
                local_word_pair_test=lab_test(words, key) if key else {"status": "untested"})


def synthid_test(text, bundle):
    """Explicit offline research adapter. No provider credentials or network."""
    import torch
    from transformers import AutoTokenizer
    from synthid_text import detector_frequentist, logits_processing

    path = Path(bundle)
    config = json.loads((path / "watermark.json").read_text(encoding="utf-8"))
    tok = AutoTokenizer.from_pretrained(str(path / "tokenizer"), local_files_only=True,
                                        trust_remote_code=False)
    ids = tok.encode(text, add_special_tokens=False, return_tensors="pt")
    config["device"] = torch.device("cpu")
    processor = logits_processing.SynthIDLogitsProcessor(**config)
    if tok.eos_token_id is None:
        raise ValueError("Matching tokenizer must define an EOS token.")
    if ids.shape[1] < config["ngram_len"]:
        return {"status": "insufficient tokens"}
    _, mask = processor.compute_g_values_and_mask(ids, eos_token_id=tok.eos_token_id)
    if not mask.any().item():
        return {"status": "no scoreable positions"}
    detector = detector_frequentist.FrequentistDetector(processor, eos_token_id=tok.eos_token_id)
    p = float(detector.p_value(ids).item())
    if not 0 <= p <= 1:
        raise ValueError("Detector returned an invalid p-value.")
    return dict(status="signal detected" if p <= 0.001 else "threshold not reached",
                p_value=p, alpha=0.001, scope="supplied local SynthID configuration")
