import os
import sys
import tempfile
import unittest

from textevidence import inputs
from textevidence.gui.state import Session
from textevidence.gui.textindex import tk_index


class StateTests(unittest.TestCase):
    def test_generations_and_staleness(self):
        s = Session()
        s.load(inputs.from_text("hello world", kind="example"))
        gen = s.begin()
        s.editor_changed("hello world!")          # edit during analysis
        self.assertFalse(s.accept(gen, object()))
        self.assertIsNone(s.result)
        gen = s.begin()
        self.assertTrue(s.accept(gen, object()))
        self.assertTrue(s.is_current)
        s.settings_changed()                       # key changed
        self.assertTrue(s.is_stale)

    def test_snapshot_kinds(self):
        s = Session()
        self.assertEqual(s.snapshot("pasted").kind, "paste")
        src = inputs.from_text("file text", kind="file", name="a.txt")
        s.load(src)
        self.assertIs(s.snapshot("file text"), src)
        edited = s.snapshot("file text edited")
        self.assertEqual((edited.kind, edited.name), ("edited_file", "a.txt"))
        self.assertIsNone(edited.document)

    def test_tk_index_uses_code_point_columns(self):
        text = "a\nb😀c\n\nxy"
        self.assertEqual(tk_index(text, 4), "2.0 + 2 chars")
        self.assertEqual(tk_index(text, 7), "4.0 + 0 chars")


@unittest.skipUnless(os.environ.get("TEI_GUI_TESTS") == "1", "set TEI_GUI_TESTS=1 to drive the real window")
class GuiSmokeTests(unittest.TestCase):
    def test_self_test(self):
        from textevidence.gui.selftest import run_self_test
        for lang in ("en", "fr-CA"):
            self.assertEqual(run_self_test(tempfile.mkdtemp(), lang), 0)
