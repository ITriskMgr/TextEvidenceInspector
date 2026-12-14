import unittest

from tests.helpers import FIXTURES
from textevidence import inputs
from textevidence.clean import CleanOptions, clean_source, clean_text


class CleanTests(unittest.TestCase):
    def test_removes_smuggling_keeps_legitimate_uses(self):
        text = ("a\u200bb \U0001F468\u200d\U0001F469 Bonjour\u00a0! p\u0430ypal \u202eevil\u202c "
                "\U0001F3F4\U000E0067\U000E0062\U000E0073\U000E0063\U000E0074\U000E007F x\U000E0041y")
        r = clean_text(text)
        self.assertNotIn("\u200b", r.text)
        self.assertIn("\U0001F468\u200d\U0001F469", r.text)
        self.assertIn("Bonjour\u00a0!", r.text)
        self.assertIn("paypal", r.text)
        self.assertNotIn("\u202e", r.text)
        self.assertIn("\U000E0067", r.text)          # emoji flag tags kept
        self.assertNotIn("\U000E0041", r.text)       # stray tag removed
        self.assertEqual(r.counts["homoglyph"], 1)
        self.assertEqual(len(r.original_sha256), 64)
        self.assertNotEqual(r.original_sha256, r.cleaned_sha256)

    def test_never_removes_disclosures(self):
        text = "Ce texte a été généré par ChatGPT. As an AI language model, I cannot."
        r = clean_text(text, CleanOptions(**{k: True for k in CleanOptions.__dataclass_fields__}))
        self.assertEqual(r.text, text)
        self.assertEqual(r.total, 0)

    def test_log_records_changes_and_scope(self):
        r = clean_text("x\u200by\u00adz")
        log = r.log()
        self.assertEqual(log["counts"], {"invisible": 1, "soft_hyphen": 1})
        self.assertEqual([c["offset"] for c in log["changes"]], [1, 3])
        self.assertIn("never removed", log["scope_note"])

    def test_nfc_and_line_endings(self):
        r = clean_text("cafe\u0301\r\nfin", CleanOptions(line_endings=True))
        self.assertEqual(r.text, "café\nfin")

    def test_document_body_only(self):
        src = inputs.load_file(FIXTURES / "structure_sample.docx")
        r = clean_source(src)
        self.assertNotIn("J’ai utilisé Claude", r.text)  # comment part left out
        self.assertIn("texte rédigé avec ChatGPT", r.text)  # body disclosure kept
        self.assertEqual(set(r.removed_parts), {"comments", "footers", "tracked_deletions"})
        self.assertNotIn("\u200b", r.text)
