import unittest
from inspector import analyze, read_text, DEMO_KEY


class InspectorTests(unittest.TestCase):
    def score(self, name, key):
        return analyze(read_text(f"examples/{name}.txt"), key)["local_word_pair_test"]

    def test_positive(self):
        self.assertEqual(self.score("marked", DEMO_KEY)["status"], "signal detected")

    def test_negative(self):
        self.assertEqual(self.score("control", DEMO_KEY)["status"], "threshold not reached")

    def test_wrong_key(self):
        self.assertEqual(self.score("marked", "different")["status"], "threshold not reached")

    def test_repeated_pairs(self):
        self.assertEqual(analyze("one two " * 100, "k")["local_word_pair_test"]["unique_pairs"], 2)

    def test_short(self):
        self.assertIn("insufficient", analyze("only once", "k")["local_word_pair_test"]["status"])

    def test_unicode_and_disclosure(self):
        result = analyze("😀\u202f« Généré par Claude »")
        row = next(iter(result["format_observations"].values()))
        self.assertEqual(row["first_offsets"], [1])
        self.assertEqual(result["disclosure_count"], 1)
        self.assertEqual(result["local_word_pair_test"]["status"], "untested")

    def test_empty(self):
        with self.assertRaises(ValueError):
            analyze("  ")
