"""Source files must not contain literal invisible, format or combining characters."""
import unicodedata as ud
import unittest

from tests.helpers import ROOT


class HygieneTests(unittest.TestCase):
    def test_no_invisible_literals(self):
        bad = []
        files = list((ROOT / "textevidence").rglob("*.py")) + list((ROOT / "tests").glob("*.py")) + \
            list((ROOT / "tools").glob("*.py")) + [ROOT / "inspector.py"]
        for path in files:
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if any(ord(c) > 127 and ud.category(c)[0] in "CZM" for c in line):
                    bad.append(f"{path.relative_to(ROOT)}:{n}")
        self.assertEqual(bad, [])

    def test_no_network_imports_outside_gdocs(self):
        for path in (ROOT / "textevidence").rglob("*.py"):
            if path.name in ("gdocs.py",) or "gui" in path.parts and path.name == "dialogs.py":
                continue
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("urllib.request", text, path)
            self.assertNotIn("http.client", text, path)
