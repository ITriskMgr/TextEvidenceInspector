"""Frozen-application entry point (GUI and the tei command share it)."""
import sys

# Finder on older macOS versions may pass a process serial number argument.
sys.argv = [a for a in sys.argv if not a.startswith("-psn_")]

from textevidence.cli import main  # noqa: E402

sys.exit(main())
