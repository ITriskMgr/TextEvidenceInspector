"""Regenerate the synthetic document fixtures used by tests and the bundled examples.

All content is invented for testing. Run from the repository root:
    python3 tools/make_fixtures.py
"""
import zipfile
from pathlib import Path

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
STAMP = (2026, 12, 14, 0, 0, 0)


def write_zip(path, members):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for name, data, compress in members:
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
            z.writestr(info, data.encode("utf-8") if isinstance(data, str) else data)


def docx(path):
    doc = f'''<?xml version="1.0" encoding="UTF-8"?><w:document {W}><w:body>
<w:p><w:r><w:t xml:space="preserve">Intro paragraph with a zero\u200bwidth space. </w:t></w:r>
<w:commentRangeStart w:id="1"/><w:r><w:t>Commented words</w:t></w:r><w:commentRangeEnd w:id="1"/>
<w:ins w:id="2" w:author="Reviewer A" w:date="2026-12-01T10:00:00Z"><w:r><w:t xml:space="preserve"> inserted text</w:t></w:r></w:ins>
<w:del w:id="3" w:author="Reviewer B" w:date="2026-12-02T10:00:00Z"><w:r><w:delText>removed text</w:delText></w:r></w:del>
<w:r><w:rPr><w:vanish/></w:rPr><w:t xml:space="preserve"> hidden note</w:t></w:r></w:p>
<w:p><w:r><w:t>Seconde phrase\u00a0: texte rédigé avec ChatGPT.</w:t></w:r></w:p>
<w:sectPr/></w:body></w:document>'''
    comments = (f'<?xml version="1.0" encoding="UTF-8"?><w:comments {W}><w:comment w:id="1" w:author="Prof X" '
                'w:date="2026-12-03T00:00:00Z"><w:p><w:r><w:t>J’ai utilisé Claude pour reformuler ce paragraphe.'
                '</w:t></w:r></w:p></w:comment></w:comments>')
    footer = f'<?xml version="1.0" encoding="UTF-8"?><w:ftr {W}><w:p><w:r><w:t>Footer text</w:t></w:r></w:p></w:ftr>'
    rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments" Target="comments.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/></Relationships>')
    root_rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    core = ('<?xml version="1.0" encoding="UTF-8"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>Synthetic Author</dc:creator>'
            '<dc:description>Draft generated with Copilot</dc:description></cp:coreProperties>')
    app = ('<?xml version="1.0" encoding="UTF-8"?><Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
           '<Application>Microsoft Office Word</Application><TotalTime>3</TotalTime></Properties>')
    settings = (f'<?xml version="1.0" encoding="UTF-8"?><w:settings {W}><w:trackRevisions/><w:rsids><w:rsidRoot w:val="00A1"/>'
                '<w:rsid w:val="00A1"/><w:rsid w:val="00B2"/></w:rsids></w:settings>')
    ct = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="xml" ContentType="application/xml"/></Types>')
    write_zip(path, [("[Content_Types].xml", ct, True), ("_rels/.rels", root_rels, True),
                     ("word/document.xml", doc, True), ("word/_rels/document.xml.rels", rels, True),
                     ("word/comments.xml", comments, True), ("word/footer1.xml", footer, True),
                     ("docProps/core.xml", core, True), ("docProps/app.xml", app, True),
                     ("word/settings.xml", settings, True)])


def odt(path):
    ns = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" xmlns:dc="http://purl.org/dc/elements/1.1/" '
          'xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0"')
    content = f'''<?xml version="1.0" encoding="UTF-8"?><office:document-content {ns} office:version="1.3"><office:body><office:text>
<text:tracked-changes text:track-changes="true">
 <text:changed-region text:id="ct1"><text:insertion><office:change-info><dc:creator>Relectrice</dc:creator><dc:date>2026-12-05T09:00:00</dc:date></office:change-info></text:insertion></text:changed-region>
 <text:changed-region text:id="ct2"><text:deletion><office:change-info><dc:creator>Relectrice</dc:creator><dc:date>2026-12-05T09:01:00</dc:date></office:change-info><text:p>ancienne phrase</text:p></text:deletion></text:changed-region>
</text:tracked-changes>
<text:p>Premier paragraphe<text:s text:c="2"/>avec<text:tab/>tabulation.<text:change-start text:change-id="ct1"/> Ajout suivi.<text:change-end text:change-id="ct1"/><text:change text:change-id="ct2"/></text:p>
<text:p>Texte traduit avec DeepL<text:note text:note-class="footnote"><text:note-citation>1</text:note-citation><text:note-body><text:p>Note : generated with ChatGPT.</text:p></text:note-body></text:note> et revu.</text:p>
<text:p><office:annotation office:name="a1"><dc:creator>Prof Y</dc:creator><dc:date>2026-12-06T00:00:00</dc:date><text:p>Commentaire de révision.</text:p></office:annotation>Passage annoté<office:annotation-end office:name="a1"/>.</text:p>
</office:text></office:body></office:document-content>'''
    meta = f'''<?xml version="1.0" encoding="UTF-8"?><office:document-meta {ns}><office:meta><meta:generator>LibreOffice/24.8</meta:generator><meta:initial-creator>Auteur Fictif</meta:initial-creator><meta:editing-cycles>4</meta:editing-cycles><meta:user-defined meta:name="AI-Assistant">Copilot</meta:user-defined></office:meta></office:document-meta>'''
    write_zip(path, [("mimetype", "application/vnd.oasis.opendocument.text", False),
                     ("content.xml", content, True), ("meta.xml", meta, True)])


def _varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _field(num, wire, payload):
    key = _varint((num << 3) | wire)
    if wire == 0:
        return key + _varint(payload)
    return key + _varint(len(payload)) + payload


def _snappy_literal(data):
    out = bytearray(_varint(len(data)))
    pos = 0
    while pos < len(data):
        chunk = data[pos:pos + 60]
        out.append((len(chunk) - 1) << 2)
        out += chunk
        pos += len(chunk)
    return bytes(out)


def pages(path):
    """Minimal IWA package: one body storage and one header storage (TSWP.StorageArchive, type 2001)."""
    stream = bytearray()
    for ident, kind, text in ((1, 0, "Corps du document Pages.\nRédigé avec Claude, puis relu.\n"),
                              (2, 1, "En-tête")):
        payload = _field(1, 0, kind) + _field(3, 2, text.encode("utf-8"))
        info = _field(1, 0, ident) + _field(2, 2, _field(1, 0, 2001) + _field(3, 0, len(payload)))
        stream += _varint(len(info)) + info + payload
    compressed = _snappy_literal(bytes(stream))
    iwa = b"\x00" + len(compressed).to_bytes(3, "little") + compressed
    plist = ('<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><array>'
             '<string>Template: Blank</string><string>M14.0-7040-1</string></array></plist>\n')
    write_zip(path, [("Index/Document.iwa", iwa, False), ("Metadata/BuildVersionHistory.plist", plist, True)])


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    docx(root / "tests/fixtures/structure_sample.docx")
    docx(root / "textevidence/data/examples/structure_sample.docx")
    odt(root / "tests/fixtures/sample.odt")
    pages(root / "tests/fixtures/sample.pages")
    print("fixtures written")
