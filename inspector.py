"""Offline text evidence inspector. Python 3.9+."""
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


def desktop():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from tkinter.scrolledtext import ScrolledText
    root = tk.Tk()
    root.title("Text Evidence Inspector")
    root.geometry("840x760")
    panel = ttk.Frame(root, padding=14)
    panel.pack(fill="both", expand=True)
    ttk.Label(panel, text="Text Evidence Inspector", font=("Helvetica", 20, "bold")).pack(anchor="w")
    ttk.Label(panel, text="Paste a passage or open a UTF-8 text file. Analysis runs locally.").pack(anchor="w")
    source = ScrolledText(panel, height=10, wrap="word")
    source.pack(fill="both", expand=True, pady=6)
    ttk.Label(panel, text="Optional WordPair-HMAC-v1 research key").pack(anchor="w")
    key = ttk.Entry(panel, show="•")
    key.pack(fill="x")
    bar = ttk.Frame(panel)
    bar.pack(fill="x", pady=8)
    output = ScrolledText(panel, height=16, wrap="word", state="disabled")
    output.pack(fill="both", expand=True)

    def report():
        return json.dumps(analyze(source.get("1.0", "end-1c"), key.get()), indent=2, ensure_ascii=False)

    def open_file():
        name = filedialog.askopenfilename()
        if name:
            data = read_text(name)
            source.delete("1.0", "end")
            source.insert("1.0", data)
            display("")

    def display(value):
        output.configure(state="normal")
        output.delete("1.0", "end")
        output.insert("1.0", value)
        output.configure(state="disabled")

    def save():
        value = report()
        name = filedialog.asksaveasfilename(defaultextension=".json")
        if name:
            Path(name).write_text(value, encoding="utf-8")
            display(value)

    def guarded(action):
        try:
            action()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Text inspection", str(exc))

    for label, action in [("Open text", open_file), ("Analyze", lambda: display(report())),
                          ("Save current report", save)]:
        ttk.Button(bar, text=label, command=lambda f=action: guarded(f)).pack(side="left", padx=3)
    root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", help="UTF-8 text file. Omit to open desktop.")
    parser.add_argument("--key-file", help="UTF-8 WordPair-HMAC-v1 key file")
    parser.add_argument("--synthid-bundle", help="Matching local tokenizer and watermark.json")
    args = parser.parse_args()
    if args.file:
        try:
            passage = read_text(args.file)
            secret = read_text(args.key_file).rstrip("\r\n") if args.key_file else None
            if args.key_file and not secret:
                raise ValueError("Empty key file.")
            result = analyze(passage, secret)
            if args.synthid_bundle:
                result["local_synthid_test"] = synthid_test(passage, args.synthid_bundle)
            print(json.dumps(result, indent=2, ensure_ascii=False))
        except (ImportError, ValueError, OSError, KeyError, TypeError, RuntimeError) as exc:
            parser.exit(2, f"Inspection failed: {exc}\n")
    else:
        desktop()
