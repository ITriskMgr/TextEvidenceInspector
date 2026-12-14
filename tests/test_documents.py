from pathlib import Path
import io
import os
import tempfile
import unittest
import zipfile

from tests.helpers import FIXTURES
from textevidence import documents, engine, inputs
from textevidence.documents import DocumentError, iwa
from textevidence.model import M_DISCLOSURE, M_STRUCTURE


class DocumentTests(unittest.TestCase):
    def test_docx_parts_and_structure(self):
        src = inputs.load_file(FIXTURES / "structure_sample.docx")
        doc = src.document
        self.assertEqual([p.name for p in doc.parts], ["body", "footers", "comments", "tracked_deletions"])
        codes = {i.code: i for i in doc.items}
        for code in ("doc.tracked_insertion", "doc.tracked_deletion", "doc.comment", "doc.comment_anchor",
                     "doc.hidden_text", "doc.revision_save_ids", "doc.track_changes_enabled",
                     "doc.ai_metadata_mention"):
            self.assertIn(code, codes)
        ins = codes["doc.tracked_insertion"]
        self.assertEqual(src.text[slice(*ins.spans[0])], " inserted text")
        self.assertEqual(ins.personal["authors"], ["Reviewer A"])
        self.assertNotIn("removed text", src.text[doc.parts[0].start:doc.parts[0].end])
        self.assertEqual(src.text[slice(*codes["doc.comment_anchor"].spans[0])], "Commented words")
        self.assertEqual(src.text[slice(*codes["doc.hidden_text"].spans[0])], " hidden note")

    def test_comment_disclosure_attributed_to_comments_part(self):
        src = inputs.load_file(FIXTURES / "structure_sample.docx")
        r = engine.analyze(engine.AnalysisRequest(src))
        op = next(f for f in r.findings_for(M_DISCLOSURE) if f.code == "disclosure.operation")
        self.assertIn("part:comments", op.occurrences[0].flags)
        self.assertEqual(r.method(M_STRUCTURE).statistics["format"], "docx")
        self.assertNotEqual(src.file_sha256, r.text_sha256)

    def test_odt(self):
        src = inputs.load_file(FIXTURES / "sample.odt")
        doc = src.document
        self.assertEqual([p.name for p in doc.parts], ["body", "footnotes", "comments", "tracked_deletions"])
        self.assertIn("Premier paragraphe  avec\ttabulation.", src.text)
        codes = {i.code: i for i in doc.items}
        self.assertEqual(src.text[slice(*codes["doc.tracked_insertion"].spans[0])], " Ajout suivi.")
        self.assertEqual(src.text[slice(*codes["doc.comment_anchor"].spans[0])], "Passage annoté")
        self.assertIn("doc.ai_metadata_mention", codes)
        r = engine.analyze(engine.AnalysisRequest(src))
        flags = [o.flags for f in r.findings_for(M_DISCLOSURE) for o in f.occurrences]
        self.assertIn(("part:footnotes",), flags)

    def test_pages_iwa(self):
        src = inputs.load_file(FIXTURES / "sample.pages")
        self.assertEqual(src.document.format, "pages")
        self.assertEqual([p.name for p in src.document.parts], ["body", "headers"])
        self.assertTrue(src.text.startswith("Corps du document Pages.\nRédigé avec Claude"))
        hist = next(i for i in src.document.items if i.code == "doc.app_version_history")
        self.assertEqual(hist.details["entries"], ["Template: Blank", "M14.0-7040-1"])

    def test_snappy_copy_ops(self):
        # "abcabcabcd": literal "abc", copy offset 3 length 6, literal "d"
        data = bytes([10, 0x08]) + b"abc" + bytes([0x09, 3]) + bytes([0x00]) + b"d"
        self.assertEqual(iwa.snappy_decompress(data), b"abcabcabcd")

    def test_rejects_dtd_and_bad_packages(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bomb.docx")
            Path(path).write_bytes(buf.getvalue())
            with self.assertRaises(inputs.InputError) as cm:
                inputs.load_file(path)
            self.assertEqual(cm.exception.code, "doc.unsafe_xml")
            bad = os.path.join(d, "bad.docx")
            Path(bad).write_bytes(b"not a zip")
            with self.assertRaises(inputs.InputError) as cm:
                inputs.load_file(bad)
            self.assertEqual(cm.exception.code, "doc.not_a_package")

    def test_mc_fallback_not_duplicated(self):
        w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        mc = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
        doc = (f'<w:document {w} {mc}><w:body><w:p><w:r><mc:AlternateContent><mc:Choice Requires="wps">'
               f'<w:txbxContent><w:p><w:r><w:t>Box</w:t></w:r></w:p></w:txbxContent></mc:Choice><mc:Fallback>'
               f'<w:txbxContent><w:p><w:r><w:t>Box</w:t></w:r></w:p></w:txbxContent></mc:Fallback>'
               f'</mc:AlternateContent></w:r></w:p></w:body></w:document>')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", doc)
        from textevidence.documents.ooxml import extract_docx
        self.assertEqual(extract_docx(buf).text.count("Box"), 1)
