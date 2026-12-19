"""Replace invisible or combining literal characters in source files with \\u escapes.

Source files must stay free of literal format, space-variant, control and
combining characters (tests/test_source_hygiene.py enforces this).
"""
import pathlib
import sys
import unicodedata as ud


def fix(path):
    text = path.read_text(encoding="utf-8")
    out = []
    for c in text:
        if ord(c) > 127 and ud.category(c)[0] in "CZM":
            out.append(f"\\U{ord(c):08x}" if ord(c) > 0xFFFF else f"\\u{ord(c):04x}")
        else:
            out.append(c)
    new = "".join(out)
    if new != text:
        path.write_text(new, encoding="utf-8")
        print("escaped", path)


for arg in sys.argv[1:] or ["textevidence", "tests", "tools", "inspector.py"]:
    p = pathlib.Path(arg)
    for f in ([p] if p.is_file() else p.rglob("*.py")):
        fix(f)
