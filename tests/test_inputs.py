import hashlib
import os
import tempfile
import unittest

from tests.helpers import EXAMPLES, GOLDEN
from textevidence import inputs
from textevidence.inputs import InputError


class InputTests(unittest.TestCase):
    def write(self, data, name="in.txt"):
        d = tempfile.mkdtemp()
        path = os.path.join(d, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_exact_limit_and_one_over(self):
        self.assertEqual(inputs.load_file(self.write(b"a" * 2_000_000)).text_bytes, 2_000_000)
        with self.assertRaises(InputError) as cm:
            inputs.load_file(self.write(b"a" * 2_000_001))
        self.assertEqual(cm.exception.code, "input.too_large")
        with self.assertRaises(InputError):
            inputs.from_text("é" * 1_000_001)  # 2,000,002 bytes

    def test_multibyte_limit_counts_bytes(self):
        self.assertEqual(inputs.from_text("é" * 1_000_000).text_bytes, 2_000_000)

    def test_bom_and_crlf_kept_and_digest_matches_file(self):
        path = GOLDEN / "mixed_input.txt"
        src = inputs.load_file(path)
        self.assertTrue(src.bom)
        self.assertEqual(src.line_endings, "mixed")
        self.assertTrue(src.text.startswith("\ufeff"))
        self.assertEqual(hashlib.sha256(src.text.encode()).hexdigest(), src.file_sha256)

    def test_malformed_empty_blank(self):
        for data, code in ((b"ab\xffcd", "input.malformed_utf8"), (b"", "input.empty"),
                           (b"  \n\t", "input.empty"), (b"\xef\xbb\xbf  ", "input.empty")):
            with self.assertRaises(InputError) as cm:
                inputs.load_file(self.write(data))
            self.assertEqual(cm.exception.code, code)

    def test_malformed_position(self):
        with self.assertRaises(InputError) as cm:
            inputs.load_file(self.write(b"abc\xff"))
        self.assertEqual(cm.exception.params["position"], 3)

    def test_non_ascii_path_with_spaces(self):
        path = self.write("Texte réel".encode(), name="dossier é/à lire.txt".replace("/", " "))
        self.assertEqual(inputs.load_file(path).name, os.path.basename(path))

    def test_missing_directory_and_shortcut(self):
        for path, code in (("/nonexistent/x.txt", "input.read_failed"),
                           (tempfile.gettempdir(), "input.not_a_file"),
                           ("doc.gdoc", "input.google_shortcut")):
            with self.assertRaises(InputError) as cm:
                inputs.load_file(path)
            self.assertEqual(cm.exception.code, code)

    def test_example_storage_paths_independent_of_cwd(self):
        cwd = os.getcwd()
        try:
            os.chdir(tempfile.gettempdir())
            from textevidence import resources
            self.assertTrue(resources.example_path("marked").exists())
            self.assertEqual(resources.demo_key(), "public-classroom-example")
        finally:
            os.chdir(cwd)

    def test_bundled_examples_match_legacy_examples(self):
        from textevidence import resources
        for name in ("marked.txt", "control.txt", "example.key"):
            self.assertEqual(resources.resource_path(f"data/examples/{name}").read_bytes(),
                             (EXAMPLES / name).read_bytes())
