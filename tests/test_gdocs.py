from pathlib import Path
import json
import os
import tempfile
import unittest
from urllib.parse import parse_qs, urlparse

from textevidence.documents import DocumentError, gdocs


class GoogleDocsTests(unittest.TestCase):
    def test_references(self):
        r = gdocs.parse_reference("https://docs.google.com/document/d/1AbCdEfGhIjKlMnOpQrStUvWxYz012345/edit?resourcekey=0-xyz")
        self.assertEqual((r.doc_id, r.resource_key), ("1AbCdEfGhIjKlMnOpQrStUvWxYz012345", "0-xyz"))
        self.assertEqual(gdocs.parse_reference("1AbCdEfGhIjKlMnOpQrStUvWxYz012345").doc_id,
                         "1AbCdEfGhIjKlMnOpQrStUvWxYz012345")
        with self.assertRaises(DocumentError):
            gdocs.parse_reference("https://example.com/not-a-doc")

    def test_shortcut(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.gdoc")
            Path(p).write_text(json.dumps({"": "", "doc_id": "1AbCdEfGhIjKlMnOpQrStUvWxYz012345",
                                          "email": "x", "resource_key": ""}))
            self.assertEqual(gdocs.read_shortcut(p).doc_id, "1AbCdEfGhIjKlMnOpQrStUvWxYz012345")

    def test_pkce_and_authorization_url(self):
        verifier, challenge = gdocs.pkce_pair()
        self.assertGreaterEqual(len(verifier), 43)
        url = gdocs.authorization_url("cid", "http://127.0.0.1:5555", challenge, "st")
        q = parse_qs(urlparse(url).query)
        self.assertEqual(q["scope"], [gdocs.SCOPE])
        self.assertTrue(q["scope"][0].endswith("drive.readonly"))
        self.assertEqual(q["code_challenge_method"], ["S256"])
        self.assertNotIn("client_secret", q)

    def test_unconfigured(self):
        os.environ["TEI_GOOGLE_CLIENT_FILE"] = "/nonexistent/client.json"
        try:
            self.assertFalse(gdocs.is_configured())
        finally:
            del os.environ["TEI_GOOGLE_CLIENT_FILE"]
