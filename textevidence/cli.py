"""Command-line interface.

Without --format the 0.1.0 behaviour is preserved byte for byte for UTF-8 text
files (legacy JSON on stdout, "Inspection failed: ..." and exit status 2 on
error). Word, OpenDocument and Pages files, --format json/html, --clean and
--gdoc use the desktop engine and the versioned report schema.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import webbrowser
from typing import List, Optional

from . import APP_VERSION

LEGACY_DESCRIPTION = "Offline text evidence inspector. Python 3.9+."


def _legacy(args, parser) -> int:
    from .legacy import analyze, read_text, synthid_test
    try:
        passage = read_text(args.file)
        secret = read_text(args.key_file).rstrip("\r\n") if args.key_file else None
        if args.key_file and not secret:
            raise ValueError("Empty key file.")
        result = analyze(passage, secret)
        if args.synthid_bundle:
            result["local_synthid_test"] = synthid_test(passage, args.synthid_bundle)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (ImportError, ValueError, OSError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(2, f"Inspection failed: {exc}\n")
    return 0


def _message(t, exc) -> str:
    code = getattr(exc, "code", None)
    if code and t.has(code):
        return t(code, **getattr(exc, "params", {}))
    return str(exc)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=LEGACY_DESCRIPTION)
    parser.add_argument("file", nargs="?", help="UTF-8 text file. Omit to open desktop.")
    parser.add_argument("--key-file", help="UTF-8 WordPair-HMAC-v1 key file")
    parser.add_argument("--synthid-bundle", help="Matching local tokenizer and watermark.json")
    new = parser.add_argument_group("desktop report options (0.2)")
    new.add_argument("--format", choices=("legacy", "json", "html"),
                     help="legacy (default for .txt), json (versioned schema) or html")
    new.add_argument("--lang", choices=("en", "fr-CA"), help="report and message language")
    new.add_argument("--include-excerpts", action="store_true",
                     help="add source excerpts, file name and people's names to the report")
    new.add_argument("--key-label", help="non-secret label recorded for the key")
    new.add_argument("--demo-key", action="store_true", help="use the public demonstration key")
    new.add_argument("--run-synthid", action="store_true", help="run SynthID with --synthid-bundle (json/html)")
    new.add_argument("--output", "-o", help="write the report to this file (atomic)")
    new.add_argument("--force", action="store_true", help="overwrite --output or --clean targets")
    new.add_argument("--clean", metavar="OUT.txt",
                     help="write a cleaned copy and OUT.txt.cleaning-log.json; the input is unchanged")
    new.add_argument("--gdoc", metavar="URL_OR_ID",
                     help="import a Google Docs document (connects to Google; see docs)")
    new.add_argument("--self-test", metavar="DIR", help=argparse.SUPPRESS)
    new.add_argument("--version", action="version", version=f"Text Evidence Inspector {APP_VERSION}")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        from .gui.selftest import run_self_test
        return run_self_test(args.self_test, args.lang)
    if not args.file and not args.gdoc:
        from .gui.app import run
        run(locale=args.lang)
        return 0
    from .documents import detect_format
    is_document = bool(args.file) and detect_format(args.file) is not None
    new_path = (args.format in ("json", "html") or args.clean or args.gdoc or is_document
                or args.demo_key or args.key_label or args.include_excerpts or args.output)
    if not new_path:
        return _legacy(args, parser)
    return _desktop(args, parser)


def _desktop(args, parser) -> int:
    from . import engine, inputs, report, resources
    from .clean import clean_source
    from .export import atomic_write_text
    from .i18n import Translator, normalize_locale
    from .syslocale import system_locale
    t = Translator(args.lang or normalize_locale(system_locale()))
    try:
        if args.gdoc:
            from .documents import gdocs
            ref = gdocs.parse_reference(args.gdoc)
            print(t("cli.gdoc_browser"), file=sys.stderr)
            source = inputs.from_google_doc(gdocs.import_document(ref, webbrowser.open))
        else:
            source = inputs.load_file(args.file)
        key = None
        if args.demo_key:
            key = resources.demo_key()
        elif args.key_file:
            key = inputs.load_file(args.key_file).text.rstrip("\r\n")
        if args.clean:
            if os.path.exists(args.clean) and not args.force:
                raise FileExistsError(args.clean)
            cleaned = clean_source(source)
            atomic_write_text(args.clean, cleaned.text)
            atomic_write_text(args.clean + ".cleaning-log.json",
                              json.dumps(cleaned.log(), indent=2, ensure_ascii=False) + "\n")
            print(t("cli.cleaned", total=t.number(cleaned.total), path=args.clean), file=sys.stderr)
            if not args.format and not args.output:
                return 0
        request = engine.AnalysisRequest(source, key=key, key_label=args.key_label,
                                         demo_key=args.demo_key, synthid_bundle=args.synthid_bundle,
                                         run_synthid=bool(args.run_synthid and args.synthid_bundle))
        result = engine.analyze(request)
        fmt = args.format if args.format in ("json", "html") else "json"
        text = (report.render_html(result, t, args.include_excerpts) if fmt == "html"
                else report.to_json_text(result, args.include_excerpts))
        if args.output:
            if os.path.exists(args.output) and not args.force:
                raise FileExistsError(args.output)
            atomic_write_text(args.output, text)
        else:
            sys.stdout.write(text)
    except FileExistsError as exc:
        parser.exit(2, t("cli.failed", message=t("cli.exists", path=str(exc))) + "\n")
    except (ValueError, OSError) as exc:
        parser.exit(2, t("cli.failed", message=_message(t, exc)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
