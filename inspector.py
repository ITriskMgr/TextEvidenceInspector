"""Offline text evidence inspector. Python 3.9+."""
# Compatibility entry point. The 0.1.0 functions remain importable from here;
# the implementation lives in the textevidence package.
import sys

from textevidence.legacy import (DEMO_KEY, DISCLOSURES, MAX_BYTES, VERSION, WORDS,  # noqa: F401
                                 analyze, green, lab_test, read_text, synthid_test)


def desktop(locale=None):
    from textevidence.gui.app import run
    run(locale=locale)


if __name__ == "__main__":
    from textevidence.cli import main
    sys.exit(main())
