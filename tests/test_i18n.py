import subprocess
import sys
import unittest

from tests.helpers import ROOT
from textevidence.i18n import Translator, normalize_locale


class I18nTests(unittest.TestCase):
    def test_catalog_parity_placeholders_and_usage(self):
        proc = subprocess.run([sys.executable, str(ROOT / "tools" / "check_catalogs.py")], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_glossary(self):
        en, fr = Translator("en"), Translator("fr-CA")
        self.assertEqual(fr("btn.analyze"), "Analyser le texte")
        self.assertEqual(en("outcome.signal_detected"), "Signal detected for this key (probabilistic, not conclusive)")
        self.assertEqual(fr("outcome.signal_detected"), "Signal détecté pour cette clé (probabiliste, non concluant)")
        self.assertEqual(fr("outcome.threshold_not_reached"), "Seuil de détection non atteint (ne prouve pas une rédaction humaine)")
        self.assertEqual(fr("charname.U+00A0"), "Espace insécable")
        self.assertEqual(fr("interp.authorship"), "Ce résultat ne permet pas de déterminer qui a rédigé le texte.")

    def test_plurals_and_numbers(self):
        en, fr = Translator("en"), Translator("fr-CA")
        self.assertEqual(en("summary.observations", count=1), "1 finding")
        self.assertEqual(en("summary.observations", count=0), "0 findings")
        self.assertEqual(fr("summary.observations", count=0), "0 constat")
        self.assertEqual(fr("summary.observations", count=2), "2 constats")
        self.assertEqual(en.number(2000000), "2,000,000")
        self.assertEqual(fr.number(2000000), "2\u202f000\u202f000")
        self.assertEqual(fr.number(-51.68, 2), "\u221251,68")

    def test_locale_detection_fallback(self):
        self.assertEqual(normalize_locale("fr_CA.UTF-8"), "fr-CA")
        self.assertEqual(normalize_locale("fr-FR"), "fr-CA")
        self.assertEqual(normalize_locale("en_GB"), "en")
        self.assertEqual(normalize_locale("de_DE"), "en")
        self.assertEqual(normalize_locale(""), "en")
