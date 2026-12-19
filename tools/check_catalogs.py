"""Report message IDs used in code but missing from a catalog, and catalog parity problems."""
import json, re, pathlib, sys
from string import Formatter
root = pathlib.Path(__file__).resolve().parent.parent
cats = {loc: json.loads((root / f"textevidence/locales/{loc}.json").read_text(encoding="utf-8")) for loc in ("en", "fr-CA")}
problems = []
if set(cats["en"]) != set(cats["fr-CA"]):
    problems.append(("parity", sorted(set(cats["en"]) ^ set(cats["fr-CA"]))))
for k in cats["en"]:
    ph = lambda s: sorted({f for _, f, _, _ in Formatter().parse(s) if f})
    if k in cats["fr-CA"] and ph(cats["en"][k]) != ph(cats["fr-CA"][k]):
        problems.append(("placeholders", k))
keys = set(cats["en"])
plural_bases = {k.rsplit(".", 1)[0] for k in keys if k.endswith((".one", ".other"))}
src = "\n".join(p.read_text(encoding="utf-8") for p in (root / "textevidence").rglob("*.py"))
used = set(re.findall(r"""\bt\(\s*["']([a-z_][a-zA-Z0-9_.\-+]*)["']""", src))
used |= set(re.findall(r"""_label\([^)]*?["']([a-z_][a-zA-Z0-9_.\-]*)["']\)""", src))
missing = sorted(k for k in used if "." in k and k not in keys and k not in plural_bases)
if missing:
    problems.append(("missing", missing))
# dynamic families
from importlib import import_module
sys.path.insert(0, str(root))
need = []
for code in ["char." + c for c in import_module("textevidence.chars").CLASS_REFS] + \
            ["normalization.not_nfc", "script.mixed_word", "disclosure.creation", "disclosure.operation",
             "disclosure.self_reference", "disclosure.transcript_label"]:
    need += [f"finding.{code}", f"expl.{code}"]
m = import_module("textevidence.model")
for s in m.STATUSES: need.append(f"status.{s}")
for mid in [v for k, v in vars(m).items() if k.startswith("M_")]: need.append(f"method.{mid}")
for k in ("paste", "file", "example", "edited_file", "edited_example", "cleaned"): need.append(f"kind.{k}")
for k in import_module("textevidence.clean").CleanOptions.__dataclass_fields__: need.append(f"clean.opt.{k}")
miss2 = sorted(k for k in need if k not in keys)
if miss2:
    problems.append(("missing_dynamic", miss2))
for p in problems: print(*p)
sys.exit(1 if problems else 0)
