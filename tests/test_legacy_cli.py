"""0.1.0 command-line compatibility: byte-exact stdout, exit status and error prefix."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

from tests.helpers import EXAMPLES, GOLDEN, ROOT


def run(*args, cwd=None):
    # On Windows, Python's text-mode stdout uses the console code page and writes CRLF. Those are
    # properties of the platform, not of the 0.1.0 output, so the comparison asks for UTF-8 and
    # undoes the newline translation there; elsewhere the bytes are compared exactly as written.
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.run([sys.executable, str(ROOT / "inspector.py"), *map(str, args)],
                          capture_output=True, cwd=cwd or tempfile.gettempdir(), env=env)
    if os.name == "nt":
        proc.stdout = proc.stdout.replace(b"\r\n", b"\n")
    return proc


class LegacyCliTests(unittest.TestCase):
    def golden(self, name, *args):
        proc = run(*args)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, (GOLDEN / name).read_bytes())

    def test_marked_with_key(self):
        self.golden("marked_key.json", EXAMPLES / "marked.txt", "--key-file", EXAMPLES / "example.key")

    def test_control_with_key(self):
        self.golden("control_key.json", EXAMPLES / "control.txt", "--key-file", EXAMPLES / "example.key")

    def test_no_key(self):
        self.golden("marked_nokey.json", EXAMPLES / "marked.txt")

    def test_bom_crlf_unicode_sample(self):
        self.golden("mixed.json", GOLDEN / "mixed_input.txt")

    def test_runs_from_any_working_directory(self):
        proc = run(EXAMPLES / "marked.txt", cwd=str(ROOT / "textevidence"))
        self.assertEqual(proc.stdout, (GOLDEN / "marked_nokey.json").read_bytes())

    def test_wrong_key_stays_below_threshold(self):
        with tempfile.TemporaryDirectory() as d:
            key = os.path.join(d, "k.key")
            Path(key).write_text("different\n")
            proc = run(EXAMPLES / "marked.txt", "--key-file", key)
        self.assertIn(b'"status": "threshold not reached"', proc.stdout)

    def errors(self, data, expected):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "in.txt")
            Path(path).write_bytes(data)
            proc = run(path)
        self.assertEqual(proc.returncode, 2)
        self.assertTrue(proc.stderr.startswith(b"Inspection failed: " + expected), proc.stderr)
        self.assertEqual(proc.stdout, b"")

    def test_blank(self):
        self.errors(b"  \n", b"Provide nonempty text up to 2 MB.")

    def test_malformed_utf8(self):
        self.errors(b"ab\xffcd", b"'utf-8' codec can't decode byte 0xff")

    def test_one_byte_over_limit(self):
        self.errors(b"a" * 2_000_001, b"Text exceeds 2 MB.")

    def test_exactly_at_limit(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "in.txt")
            Path(path).write_bytes(b"a" * 2_000_000)
            proc = run(path)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_missing_file(self):
        proc = run("/nonexistent/x.txt")
        self.assertEqual(proc.returncode, 2)
        self.assertTrue(proc.stderr.startswith(b"Inspection failed: [Errno 2]"))

    def test_empty_key_file(self):
        with tempfile.TemporaryDirectory() as d:
            key = os.path.join(d, "k.key")
            Path(key).write_text("\n")
            proc = run(EXAMPLES / "marked.txt", "--key-file", key)
        self.assertEqual(proc.returncode, 2)
        self.assertTrue(proc.stderr.startswith(b"Inspection failed: "))

    def test_synthid_without_dependencies_fails_cleanly(self):
        try:
            import torch  # noqa: F401
            self.skipTest("torch installed")
        except ImportError:
            pass
        proc = run(EXAMPLES / "marked.txt", "--synthid-bundle", "/nonexistent")
        self.assertEqual(proc.returncode, 2)
        self.assertTrue(proc.stderr.startswith(b"Inspection failed: No module named"))
