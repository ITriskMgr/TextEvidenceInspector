# Text Evidence Inspector 0.2.0

Offline, bilingual (English / Canadian French) desktop application for reviewing a passage for evidence of generation, translation, rewriting or other AI assistance — and for the ordinary features that are often mistaken for such evidence.

*Application de bureau hors ligne et bilingue (anglais / français canadien) pour examiner un passage à la recherche d’indices de génération, de traduction, de réécriture ou d’autre assistance par IA — et des caractéristiques ordinaires souvent confondues avec de tels indices. Voir [docs/QUICKSTART.fr-CA.md](docs/QUICKSTART.fr-CA.md).*

The unit of evidence is a **finding about a specified passage and method**. The tool never produces an overall “percentage written by AI”, a misconduct judgment, or a provider identification inferred from typography. Authorship cannot be determined from its results, and a passage without a detected mark can still be machine-generated.

## What it inspects

| Method | What it reports |
|---|---|
| Formatting and invisible characters | Zero-width characters, nonstandard spaces, bidirectional controls, tags, soft hyphens, decomposed accents, mixed-script (lookalike) words — each with context hints such as “French punctuation spacing” or “part of an emoji sequence”. |
| Disclosure and workflow phrases | English and French statements such as “generated with ChatGPT”, “traduit avec DeepL”, “as an AI language model”, chat role labels — with quotation and negation hints. Runs in both languages whatever the interface language. |
| Document structure (Word, OpenDocument, Pages, Google Docs) | Body, headers, footers, footnotes, comments and tracked deletions as separate parts; tracked insertions/deletions, comments and their anchors, hidden text, content controls, field codes, revision identifiers, add-ins, application version history, embedded media, and metadata that names an AI tool. |
| Document structure (PDF) | Text layer of every page, annotations and form field values as separate parts; text drawn invisible, transparent, in white, below 1 pt or outside the page; attachments, JavaScript, signatures, optional layers and incremental updates (counted, never opened or run); document information and XMP metadata. Encrypted PDFs and scans without a text layer are refused (no OCR). |
| WordPair-HMAC-v1 research key test | Optional keyed watermark test with a one-sided Hoeffding bound (≥ 40 distinct pairs, bound ≤ 0.001). A public demonstration key is bundled for teaching. |
| SynthID Text (experimental) | Optional local research adapter; not included in the packaged app. |
| Provider checks (OpenAI, Anthropic, Google) | Shown as **not run** with no score: no production verification is available in this release. |

Inputs: paste, UTF-8 text files, `.docx`, `.odt`, `.pages` (current and ’09 formats), `.pdf` (text layer only, no OCR), files in a **Google Drive for desktop** folder, and **Google Docs** imported on explicit request (the only network feature). Limit: 2,000,000 bytes of analyzed text.

Outputs: versioned JSON and self-contained HTML reports (in either language) from the same analysis; by default without any source text. **Clean a copy** produces a sanitized copy plus a change log (invisible/control characters, lookalike letters, unusual spaces, normalization, non-body document parts). It never removes statements about how a text was produced and does not affect statistical watermarks.

## Install

| Platform | Artifact | Status |
|---|---|---|
| macOS 11+ on Apple Silicon | `TextEvidenceInspector-0.2.0-macos-arm64.dmg` — open, drag the app to Applications | Built and smoke-tested on macOS 27.3; **not yet Developer ID signed or notarized** (Gatekeeper: right-click › Open the first time) |
| Windows 11 x64 | `TextEvidenceInspector-0.2.0-windows-x64-setup.exe` — per-user install, no administrator rights | Built and smoke-tested in CI on Windows Server 2025; **not signed, not yet tried on Windows 11** (see [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md)) |

No Python, terminal, account or internet connection is needed to use the packaged app.

## Run from source

Python 3.9+ with Tk 8.6 (python.org installers include it; Homebrew needs `python-tk`). No third-party packages are required.

```bash
python3 inspector.py                 # desktop app (or: python3 -m textevidence)
python3 inspector.py file.txt        # 0.1.0-compatible JSON on stdout
python3 inspector.py report.docx --format html --lang fr-CA -o report.html
python3 -m unittest -v               # 76 tests; TEI_GUI_TESTS=1 also drives the real window
```

See [docs/CLI.md](docs/CLI.md) for every option, including `--clean` and `--gdoc`.

## Build

* macOS: `packaging/macos/build.sh` (python.org Python 3.12, PyInstaller 6.22.3; optional `TEI_CODESIGN_IDENTITY`).
* Windows: `packaging\windows\build.ps1` then `packaging\windows\smoke.ps1` (Python 3.12 x64, Inno Setup 6; optional `TEI_SIGN_CERT_SHA1`).
* CI: `.github/workflows/build.yml` builds both natively and runs the installed-app self-test. It never publishes a release.

## Documentation

* Quick start: [English](docs/QUICKSTART.en.md) · [Français](docs/QUICKSTART.fr-CA.md)
* [Command-line guide / Guide de la ligne de commande](docs/CLI.md)
* [Google Docs setup / Configuration de Google Docs](docs/GOOGLE_DOCS_SETUP.md)
* [Design decisions](docs/DECISIONS.md) · [Release notes](docs/RELEASE_NOTES.md) · [Acceptance ledger](docs/ACCEPTANCE.md)
* Reference: [marker catalogue](docs/TextEvidenceInspector_Marker_Catalogue.md), [implementation handoff](docs/TextEvidenceInspector_Claude_Handoff.md)

## Privacy

The base application works fully offline: no telemetry, no update checks, no model downloads, no document history. Only the interface language is saved as a preference. Keys are never stored, logged or exported. Google Docs import contacts Google only after confirmation, keeps the access token in memory and records the download in the report. Secure erasure from system memory is not promised.

## License

Apache License 2.0. See [LICENSE](LICENSE).
