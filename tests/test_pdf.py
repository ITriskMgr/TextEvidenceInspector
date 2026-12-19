import base64
import json
import os
import re
import tempfile
import unittest
import zlib
from pathlib import Path

from tests import pdfbuild
from tests.helpers import ROOT
from textevidence import engine, inputs, report
from textevidence.i18n import Translator
from textevidence.documents import DocumentError, pdf
from textevidence.model import M_DISCLOSURE, M_STRUCTURE


def extract(data: bytes):
    return pdf.extract_pdf_bytes(data)


def load(data: bytes, name: str = "doc.pdf"):
    d = tempfile.mkdtemp()
    path = os.path.join(d, name)
    Path(path).write_bytes(data)
    return inputs.load_file(path)


def span_texts(x, code):
    item = next(i for i in x.items if i.code == code)
    return [x.text[s:e] for s, e in item.spans]


class PdfTextTests(unittest.TestCase):
    def test_spacing_lines_encoding_and_metadata(self):
        content = (b"BT /F1 12 Tf 72 720 Td (Hello) Tj ( world) Tj 0 -14 Td [(Second)-1000(line)] TJ ET\n"
                   b"BT /F1 12 Tf 72 680 Td (\\351t\\351 caf\\351) Tj ET")
        objs = pdfbuild.simple_page(content)
        objs[6] = (b"<< /Author (Jane Roe) /Producer (Exported from ChatGPT) "
                   b"/Title <FEFF00C9007400E9> >>")
        x = extract(pdfbuild.build(objs, info=6))
        self.assertEqual(x.format, "pdf")
        self.assertEqual(x.text, "Hello world\nSecond line\n\nété café")
        self.assertEqual([p.name for p in x.parts], ["body"])
        meta = {(m.source, m.name): m for m in x.metadata}
        self.assertTrue(meta[("Info", "Author")].personal)
        self.assertEqual(meta[("Info", "Title")].value, "Été")
        self.assertEqual(meta[("file", "page_count")].value, "1")
        codes = {i.code for i in x.items}
        self.assertIn("doc.ai_metadata_mention", codes)
        self.assertIn("pdf_spacing_reconstructed", x.limitations)

    def test_literal_string_escapes(self):
        content = b"BT /F1 12 Tf 72 720 Td (a\\(b\\) \\101(nested)\\\ncontinued) Tj ET"
        x = extract(pdfbuild.build(pdfbuild.simple_page(content)))
        self.assertEqual(x.text, "a(b) A(nested)continued")

    def test_type0_tounicode_widths_ligature_and_unmapped(self):
        cmap = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                b"1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
                b"2 beginbfchar <0001> <0048> <0002> <FB01> endbfchar\n"
                b"1 beginbfrange <0003> <0005> <0061> endbfrange\n"
                b"1 beginbfrange <0006> <0007> [<00E9> <D83DDE00>] endbfrange\n"
                b"endcmap end end")
        content = (b"BT /F1 10 Tf 50 700 Td <000100020003> Tj <0009> Tj ( ) Tj ET\n"
                   b"BT /F1 10 Tf 50 680 Td <00040006> Tj 200 0 Td <0007> Tj ET")
        objs = pdfbuild.simple_page(content, compress=True)
        objs[4] = (b"<< /Type /Font /Subtype /Type0 /BaseFont /ABCDEF+Test /Encoding /Identity-H "
                   b"/DescendantFonts [6 0 R] /ToUnicode 7 0 R >>")
        objs[6] = (b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /ABCDEF+Test /DW 1000 "
                   b"/W [1 [600 600] 3 9 500] >>")
        objs[7] = pdfbuild.flate(cmap)
        x = extract(pdfbuild.build(objs))
        self.assertTrue(x.text.startswith("Hfia"))
        self.assertIn("bé \U0001F600", x.text)
        self.assertIn("pdf_ligatures_expanded", x.limitations)
        self.assertIn("pdf_text_incomplete", x.limitations)
        unmapped = next(i for i in x.items if i.code == "doc.pdf_unmapped_glyphs")
        self.assertEqual(unmapped.count, 2)        # <0009> and the bytes "( )" read as one 2-byte code

    def test_differences_and_glyph_names(self):
        content = b"BT /F1 12 Tf 72 720 Td <414243> Tj ET"
        objs = pdfbuild.simple_page(content)
        objs[4] = (b"<< /Type /Font /Subtype /Type1 /BaseFont /Custom /Encoding << /BaseEncoding /WinAnsiEncoding "
                   b"/Differences [65 /eacute /uni00E7 /f_f] >> >>")
        x = extract(pdfbuild.build(objs))
        self.assertEqual(x.text, "éçff")

    def test_form_xobject_and_inline_image(self):
        content = (b"BI /W 2 /H 1 /BPC 8 /CS /G ID \x00\xffEI and more\n EI\n"
                   b"q 1 0 0 1 100 100 cm /X1 Do Q")
        objs = pdfbuild.simple_page(content, resources=b"<< /Font << /F1 4 0 R >> /XObject << /X1 6 0 R >> >>")
        objs[6] = (b"<< /Type /XObject /Subtype /Form /BBox [0 0 500 500] /Resources << /Font << /F1 4 0 R >> >> >>",
                   b"BT /F1 12 Tf 0 0 Td (Inside form) Tj ET /X1 Do")
        x = extract(pdfbuild.build(objs))
        self.assertEqual(x.text, "Inside form")
        media = next(i for i in x.items if i.code == "doc.embedded_media")
        self.assertEqual(media.details["by_type"], {"inline": 1})


    def test_unmapped_glyph_does_not_split_word(self):
        objs = pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td (ab\\001cd) Tj ET")
        objs[4] = (b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                   b"/Encoding << /BaseEncoding /WinAnsiEncoding /Differences [1 /g731] >> >>")
        x = extract(pdfbuild.build(objs))
        self.assertEqual(x.text, "abcd")
        self.assertIn("pdf_text_incomplete", x.limitations)

    def test_double_spaced_lines_are_not_paragraphs(self):
        content = (b"BT /F1 12 Tf 28 TL 72 700 Td (one) Tj T* (two) Tj T* (three) Tj "
                   b"0 -60 Td (four) Tj ET")
        x = extract(pdfbuild.build(pdfbuild.simple_page(content)))
        self.assertEqual(x.text, "one\n\ntwo\nthree\n\nfour")

    def test_identity_h_stays_two_byte_with_one_byte_tounicode(self):
        cmap = (b"begincmap 1 begincodespacerange <00> <FF> endcodespacerange "
                b"2 beginbfchar <41> <0058> <42> <0059> endbfchar endcmap")
        objs = pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td <00410042> Tj ET")
        objs[4] = (b"<< /Type /Font /Subtype /Type0 /BaseFont /T /Encoding /Identity-H "
                   b"/DescendantFonts [6 0 R] /ToUnicode 7 0 R >>")
        objs[6] = b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /T /DW 600 >>"
        objs[7] = (b"<< >>", cmap)
        self.assertEqual(extract(pdfbuild.build(objs)).text, "XY")

    def test_embedded_font_without_encoding_is_flagged(self):
        objs = pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td (Guess) Tj ET")
        objs[4] = (b"<< /Type /Font /Subtype /TrueType /BaseFont /ABCDEF+Custom /FontDescriptor 6 0 R >>")
        objs[6] = b"<< /Type /FontDescriptor /FontName /ABCDEF+Custom /Flags 4 /FontFile2 7 0 R >>"
        objs[7] = (b"<< >>", b"\0\1\0\0")
        x = extract(pdfbuild.build(objs))
        self.assertEqual(x.text, "Guess")
        self.assertIn("pdf_font_encoding_guessed", x.limitations)
        plain = extract(pdfbuild.build(pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td (Plain) Tj ET")))
        self.assertNotIn("pdf_font_encoding_guessed", plain.limitations)


    def test_missing_glyph_keeps_the_word_gap(self):
        content = b"BT /F1 12 Tf 72 700 Td (the) Tj 6 0 Td (\\001rst) Tj ET"
        objs = pdfbuild.simple_page(content)
        objs[4] = (b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /FirstChar 1 /LastChar 1 /Widths [500] "
                   b"/Encoding << /BaseEncoding /WinAnsiEncoding /Differences [1 /g731] >> >>")
        self.assertEqual(extract(pdfbuild.build(objs)).text, "the rst")

    def test_cjk_radicals_and_arabic_forms_become_ordinary_letters(self):
        cmap = (b"begincmap 1 begincodespacerange <0000> <FFFF> endcodespacerange "
                b"3 beginbfchar <0001> <4F7F> <0002> <2F64> <0003> <FEB3> endbfchar endcmap")
        objs = pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td <00010002> Tj 0 -20 Td <0003> Tj ET")
        objs[4] = (b"<< /Type /Font /Subtype /Type0 /BaseFont /T /Encoding /Identity-H "
                   b"/DescendantFonts [6 0 R] /ToUnicode 7 0 R >>")
        objs[6] = b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /T /DW 1000 >>"
        objs[7] = (b"<< >>", cmap)
        x = extract(pdfbuild.build(objs))
        self.assertEqual(x.text, "使用\nس")
        self.assertIn("pdf_compatibility_forms_normalized", x.limitations)
        self.assertIn("pdf_rtl_visual_order", x.limitations)

    def test_tex_bitmap_font_with_numbered_glyphs(self):
        objs = pdfbuild.simple_page(b"BT /F1 1 Tf 72 700 Td <0C6E6421> Tj ET")
        objs[4] = (b"<< /Type /Font /Subtype /Type3 /FontBBox [0 0 10 10] /FontMatrix [0.1 0 0 0.1 0 0] "
                   b"/CharProcs << >> /Resources << >> /FirstChar 12 /LastChar 110 /Widths 6 0 R "
                   b"/Encoding << /Type /Encoding /Differences [12 /a12 33 /a33 100 /a100 110 /a110] >> >>")
        objs[6] = b"[" + b" ".join([b"5"] * 99) + b"]"
        x = extract(pdfbuild.build(objs))
        self.assertEqual(x.text, "find!")
        self.assertIn("pdf_font_encoding_guessed", x.limitations)

    def test_type1_builtin_encoding_from_embedded_program(self):
        program = (b"%!PS-AdobeFont-1.0: CMR10\n/Encoding 256 array\n0 1 255 {1 index exch /.notdef put} for\n"
                   b"dup 12 /fi put\ndup 97 /a put\ndup 110 /n put\nreadonly def\ncurrentfile eexec\n")
        objs = pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td <0C6E61> Tj ET")
        objs[4] = (b"<< /Type /Font /Subtype /Type1 /BaseFont /ABCDEF+CMR10 /FontDescriptor 6 0 R >>")
        objs[6] = b"<< /Type /FontDescriptor /FontName /ABCDEF+CMR10 /Flags 4 /FontFile 7 0 R >>"
        objs[7] = (b"<< /Length1 %d /Length2 0 /Length3 0 >>" % len(program), program)
        x = extract(pdfbuild.build(objs))
        self.assertEqual(x.text, "fina")
        self.assertNotIn("pdf_font_encoding_guessed", x.limitations)

    def test_text_beyond_the_analysis_limit_stops_early(self):
        original = pdf.MAX_TEXT_CHARS
        pdf.MAX_TEXT_CHARS = 20
        try:
            data = pdfbuild.build(pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td (" + b"word " * 10 + b") Tj ET"))
            with self.assertRaises(DocumentError) as cm:
                extract(data)
            self.assertEqual(cm.exception.code, "doc.too_large")
        finally:
            pdf.MAX_TEXT_CHARS = original


class PdfHiddenTextTests(unittest.TestCase):
    def test_hidden_categories(self):
        content = (b"BT /F1 12 Tf 72 700 Td (Visible) Tj ET\n"
                   b"q BT 3 Tr /F1 12 Tf 72 680 Td (Invisible words) Tj ET Q\n"
                   b"q 1 1 1 rg BT /F1 12 Tf 72 660 Td (White text) Tj ET Q\n"
                   b"q BT /F1 0.5 Tf 72 640 Td (Tiny) Tj ET Q\n"
                   b"q BT /F1 12 Tf 900 600 Td (Offpage) Tj ET Q\n"
                   b"q /GS1 gs BT /F1 12 Tf 72 560 Td (Transparent) Tj ET Q\n"
                   b"BT /F1 12 Tf 72 540 Td (Visible again) Tj ET")
        res = b"<< /Font << /F1 4 0 R >> /ExtGState << /GS1 << /ca 0 >> >> >>"
        x = extract(pdfbuild.build(pdfbuild.simple_page(content, resources=res)))
        self.assertEqual(span_texts(x, "doc.pdf_invisible_text"), ["Invisible words", "Transparent"])
        self.assertEqual(span_texts(x, "doc.pdf_white_text"), ["White text"])
        self.assertEqual(span_texts(x, "doc.pdf_tiny_text"), ["Tiny"])
        self.assertEqual(span_texts(x, "doc.pdf_offpage_text"), ["Offpage"])
        self.assertIn("Visible again", x.text)

    def test_hidden_text_reaches_report_as_structure_finding(self):
        content = b"BT /F1 12 Tf 72 700 Td (Shown) Tj ET q BT 3 Tr /F1 12 Tf 72 680 Td (Hidden line) Tj ET Q"
        src = load(pdfbuild.build(pdfbuild.simple_page(content)))
        r = engine.analyze(engine.AnalysisRequest(src))
        self.assertEqual(r.method(M_STRUCTURE).statistics["format"], "pdf")
        f = next(f for f in r.findings_for(M_STRUCTURE) if f.code == "doc.pdf_invisible_text")
        self.assertEqual(src.text[f.occurrences[0].start:f.occurrences[0].end], "Hidden line")
        data = report.build_json(r)
        self.assertEqual(data["input"]["format"], "pdf")
        self.assertIn("pdf_visual_hiding_partial", data["limitations"])
        html = report.render_html(r, Translator("fr-CA"))
        self.assertNotIn("Hidden line", json.dumps(data) + html)
        self.assertIn("PDF", html)


class PdfStructureTests(unittest.TestCase):
    def test_annotations_forms_attachments_js_signature_layers(self):
        content = b"BT /F1 12 Tf 72 700 Td (Body text) Tj ET"
        objs = pdfbuild.simple_page(
            content, extra_page=b" /Annots [6 0 R 7 0 R]",
            extra_root=b" /AcroForm << /Fields [8 0 R 9 0 R] >> /Names << /EmbeddedFiles 10 0 R >>"
                       b" /OpenAction << /S /JavaScript /JS (app.alert\\(1\\)) >>"
                       b" /OCProperties << /OCGs [13 0 R] /D << /OFF [13 0 R] >> >>")
        objs[6] = b"<< /Type /Annot /Subtype /Text /Rect [0 0 10 10] /Contents (Generated with ChatGPT) /T (Reviewer B) >>"
        objs[7] = b"<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] /A << /S /URI /URI (https://example.com) >> >>"
        objs[8] = b"<< /FT /Tx /T (name) /V (Filled value) >>"
        objs[9] = b"<< /FT /Sig /T (sig) /V 12 0 R >>"
        objs[10] = b"<< /Names [(notes.txt) 11 0 R] >>"
        objs[11] = b"<< /Type /Filespec /F (notes.txt) /EF << /F 14 0 R >> >>"
        objs[12] = b"<< /Type /Sig /Filter /Adobe.PPKLite /ByteRange [0 10 20 10] /Contents <00> >>"
        objs[13] = b"<< /Type /OCG /Name (Layer) >>"
        objs[14] = (b"<< /Type /EmbeddedFile /Subtype /text#2Fplain >>", b"attached text")
        src = load(pdfbuild.build(objs))
        x = src.document
        self.assertEqual([p.name for p in x.parts], ["body", "comments", "text_boxes"])
        codes = {i.code: i for i in x.items}
        comment = codes["doc.comment"]
        self.assertEqual(src.text[slice(*comment.spans[0])], "Generated with ChatGPT")
        self.assertEqual(comment.personal["authors"], ["Reviewer B"])
        self.assertEqual(comment.details["by_type"], {"Text": 1})
        self.assertEqual(src.text[slice(*codes["doc.pdf_form_field"].spans[0])], "Filled value")
        self.assertEqual(codes["doc.pdf_attachment"].details["types"], {"text/plain": 1})
        self.assertEqual(codes["doc.pdf_javascript"].count, 1)
        self.assertEqual(codes["doc.pdf_signature"].details, {"verified": False})
        self.assertEqual(codes["doc.pdf_optional_content"].details, {"off_by_default": 1})
        for lim in ("pdf_attachments_not_extracted", "pdf_signatures_not_verified"):
            self.assertIn(lim, x.limitations)
        self.assertNotIn("attached text", src.text)
        self.assertNotIn("example.com", src.text)
        r = engine.analyze(engine.AnalysisRequest(src))
        flags = [o.flags for f in r.findings_for(M_DISCLOSURE) for o in f.occurrences]
        self.assertIn(("part:comments",), flags)

    def test_object_stream_xref_stream_and_incremental_update(self):
        direct = {4: pdfbuild.HELVETICA,
                  5: pdfbuild.flate(b"BT /F1 12 Tf 72 700 Td (Original wording) Tj ET")}
        packed = {1: b"<< /Type /Catalog /Pages 2 0 R >>",
                  2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                  3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                     b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"}
        base = pdfbuild.build_compressed(direct, packed)
        x = extract(base)
        self.assertEqual(x.text, "Original wording")
        self.assertNotIn("doc.pdf_incremental_updates", {i.code for i in x.items})
        updated = pdfbuild.append_update(base, {5: (b"<< >>", b"BT /F1 12 Tf 72 700 Td (Revised wording) Tj ET")})
        x = extract(updated)
        self.assertEqual(x.text, "Revised wording")
        upd = next(i for i in x.items if i.code == "doc.pdf_incremental_updates")
        self.assertEqual((upd.count, upd.details["revision_count"]), (1, 2))

    def test_broken_xref_offset_falls_back_to_scan(self):
        data = pdfbuild.build(pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td (Recovered) Tj ET"))
        data = re.sub(rb"startxref\n\d+", b"startxref\n9", data)
        self.assertEqual(extract(data).text, "Recovered")
        shifted = pdfbuild.build(pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td (Shifted) Tj ET"))
        shifted = shifted.replace(b"%010d 00000 n" % 15, b"%010d 00000 n" % 16, 1)
        self.assertEqual(extract(b"junk\n" + shifted).text, "Shifted")

    def test_filters(self):
        self.assertEqual(pdf._lzw(bytes.fromhex("800B6050220C0C8501"), 1, 100), b"-----A---B")
        self.assertEqual(pdf._a85(b"<~" + base64.a85encode(b"plain words") + b"~>"), b"plain words")
        self.assertEqual(pdf._runlength(bytes([2]) + b"abc" + bytes([254]) + b"z" + bytes([128])), b"abczzz")
        stream = pdf.Stream({"Filter": ["ASCIIHexDecode", "FlateDecode"]},
                            zlib.compress(b"BT ET").hex().encode() + b">")
        self.assertEqual(pdf._Doc(pdfbuild.build(pdfbuild.simple_page(b""))).decode(stream), b"BT ET")


class PdfRefusalTests(unittest.TestCase):
    def assertCode(self, data: bytes, code: str):
        with self.assertRaises(inputs.InputError) as cm:
            load(data)
        self.assertEqual(cm.exception.code, code)

    def test_encrypted(self):
        objs = pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td (x) Tj ET")
        objs[6] = b"<< /Filter /Standard /V 2 /R 3 /O <00> /U <00> /P -4 >>"
        self.assertCode(pdfbuild.build(objs, trailer_extra=b" /Encrypt 6 0 R"), "doc.pdf_encrypted")

    def test_encrypted_with_object_and_xref_streams(self):
        direct = {4: pdfbuild.HELVETICA, 5: (b"<< /Filter /FlateDecode >>", bytes(range(7, 200))),
                  6: b"<< /Filter /Standard /V 4 /R 4 /O <00> /U <00> /P -4 >>"}
        packed = {1: b"<< /Type /Catalog /Pages 2 0 R >>",
                  2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                  3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 5 0 R >>"}
        data = pdfbuild.build_compressed(direct, packed, trailer_extra=b" /Encrypt 6 0 R")
        start = data.index(b"/Type /ObjStm")
        body = data.index(b"stream\n", start) + 7
        scrambled = data[:body] + bytes((b ^ 0x5A) for b in data[body:body + 40]) + data[body + 40:]
        self.assertCode(scrambled, "doc.pdf_encrypted")
        broken = re.sub(rb"startxref\n\d+", b"startxref\n3", scrambled)
        self.assertCode(broken, "doc.pdf_encrypted")

    def test_not_a_pdf_and_damaged(self):
        self.assertCode(b"hello, not a pdf", "doc.pdf_invalid")
        self.assertCode(b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n", "doc.pdf_invalid")

    def test_no_text_layer(self):
        objs = pdfbuild.simple_page(b"q 100 0 0 100 0 0 cm /Im1 Do Q",
                                    resources=b"<< /XObject << /Im1 6 0 R >> >>")
        objs[6] = (b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray "
                   b"/BitsPerComponent 8 /Filter /DCTDecode >>", b"\xff\xd8\xff\xd9")
        self.assertCode(pdfbuild.build(objs), "doc.pdf_no_text")

    def test_page_tree_cycle_and_self_referencing_form(self):
        objs = pdfbuild.simple_page(b"BT /F1 12 Tf 72 700 Td (Once) Tj ET /X1 Do",
                                    resources=b"<< /Font << /F1 4 0 R >> /XObject << /X1 5 0 R >> >>")
        objs[5] = (b"<< /Type /XObject /Subtype /Form /BBox [0 0 1 1] >>",
                   b"BT /F1 12 Tf 72 700 Td (Once) Tj ET /X1 Do")
        objs[2] = b"<< /Type /Pages /Kids [3 0 R 2 0 R] /Count 1 >>"
        objs[3] = objs[3].replace(b"/Contents 5 0 R", b"/Contents 6 0 R")
        objs[6] = (b"<< >>", b"/X1 Do")
        x = extract(pdfbuild.build(objs))
        self.assertEqual(x.text.split(), ["Once"])

    def test_decompression_bomb_refused(self):
        bomb = zlib.compress(b"\0" * (pdf.MAX_MEMBER_BYTES + 1024), 9)
        objs = pdfbuild.simple_page(b"")
        objs[5] = (b"<< /Filter /FlateDecode >>", bomb)
        self.assertCode(pdfbuild.build(objs), "doc.too_large")


class PdfReportPrivacyTests(unittest.TestCase):
    def test_default_reports_leave_out_personal_and_document_values(self):
        content = b"BT /F1 12 Tf 72 700 Td (Body words for the report) Tj ET"
        objs = pdfbuild.simple_page(content, extra_page=b" /Annots [6 0 R]",
                                    extra_root=b" /AcroForm << /Fields [7 0 R] >> /Metadata 9 0 R")
        objs[6] = b"<< /Type /Annot /Subtype /Text /Rect [0 0 1 1] /Contents (Secret remark) /T (Reviewer Q) >>"
        objs[7] = b"<< /FT /Tx /T (field) /V (Private answer) >>"
        objs[8] = (b"<< /Author (Jane Roe) /Title (salary-review-2026.docx) /Producer (Writer 9) "
                   b"/CreationDate (D:20261201120000Z) >>")
        xmp = (b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
               b'<rdf:Description xmlns:xmpMM="http://ns.adobe.com/xap/1.0/mm/" '
               b'xmpMM:DocumentID="uuid:abc-def-123"/></rdf:RDF></x:xmpmeta>')
        objs[9] = (b"<< /Type /Metadata /Subtype /XML >>", xmp)
        src = load(pdfbuild.build(objs, info=8))
        r = engine.analyze(engine.AnalysisRequest(src))
        default = json.dumps(report.build_json(r), ensure_ascii=False) + report.render_html(r, Translator("en"))
        for secret in ("Jane Roe", "salary-review", "Reviewer Q", "Secret remark", "Private answer",
                       "uuid:abc-def-123", "Body words"):
            self.assertNotIn(secret, default)
        self.assertIn("Writer 9", default)
        self.assertNotIn("Plain-text input", default)
        full = json.dumps(report.build_json(r, include_excerpts=True), ensure_ascii=False)
        for value in ("Jane Roe", "Reviewer Q", "Secret remark", "uuid:abc-def-123"):
            self.assertIn(value, full)


class PdfCatalogueTests(unittest.TestCase):
    def test_every_pdf_code_has_strings_in_both_locales(self):
        source = (ROOT / "textevidence" / "documents" / "pdf.py").read_text(encoding="utf-8")
        items = set(re.findall(r'StructureItem\("(doc\.[a-z_]+)"', source))
        items |= {f"doc.pdf_{k}_text" for k in pdf.HIDDEN_KINDS}
        errors = set(re.findall(r'DocumentError\("(doc\.[a-z_]+)"', source))
        block = source[source.index("    limitations = ["):]
        limits = set(re.findall(r'"([a-z_]+)"', block[:block.index("]")]))
        limits |= set(re.findall(r'limitations\.append\("([a-z_]+)"\)', source))
        for loc in ("en", "fr-CA"):
            cat = json.loads((ROOT / "textevidence" / "locales" / f"{loc}.json").read_text(encoding="utf-8"))
            missing = [k for k in sorted(items) for k in (f"finding.{k}", f"expl.{k}") if k not in cat]
            missing += [e for e in sorted(errors) if e not in cat]
            missing += [f"limitation.{c}" for c in sorted(limits) if f"limitation.{c}" not in cat]
            missing += [k for k in ("format.pdf", "detail.off_by_default.one", "detail.off_by_default.other")
                        if k not in cat]
            self.assertEqual(missing, [], loc)
