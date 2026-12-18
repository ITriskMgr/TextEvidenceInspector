# Acceptance ledger — 0.2.0 (in progress, 2026-12-14)

“pass” is used only for checks that were executed. Build: commit on branch `desktop-release`, macOS DMG sha256 `6204d389456eed68884151e40a92afafcb469bf4678f26682a11ec5420d983f0` (see `docs/evidence/0.2.0-macos/manifest.json`).

| Requirement | OS / arch | Locale | Build | Result | Evidence | Remaining action |
|---|---|---|---|---|---|---|
| 7 original unittest cases | macOS 27.2.1 arm64 | — | source | pass | `python3 -m unittest test_inspector` | — |
| Full suite (76 tests) on Python 3.9.4, 3.12.3, 3.15.2 | macOS arm64 | — | source | pass | `python3 -m unittest` | run in CI on Windows/Linux |
| Fixture counts 238/238 and 123/246, wrong key, no key | macOS arm64 | — | source | pass | `tests/test_engine.py` | — |
| Legacy CLI byte-identical (4 goldens, error prefix/exit 2) | macOS arm64 | — | source + frozen `tei` | pass | `tests/test_legacy_cli.py`; frozen `tei` vs `tests/golden/marked_key.json` | — |
| 2,000,000 bytes accepted / +1 rejected; malformed UTF-8; BOM; CRLF; non-ASCII path; empty; read failure | macOS arm64 | — | source | pass | `tests/test_inputs.py` | cancelled file dialog: manual |
| Edit during analysis discarded; stale export refused; stale highlight disabled | macOS arm64 | en, fr-CA | installed app | pass | `docs/evidence/0.2.0-macos/selftest-*.json` | — |
| Exact highlight after emoji / combining marks (every stored occurrence) | macOS arm64 | en, fr-CA | installed app | pass | self-test `highlight_exact_all_occurrences` | — |
| Save failure keeps results | macOS arm64 | — | source | partial | atomic-write unit test | GUI error path: manual |
| Catalog parity (IDs, placeholders, usage) | — | en, fr-CA | source | pass | `tools/check_catalogs.py` | French copy review by owner |
| Locale switch keeps result, offsets and hash | macOS arm64 | en↔fr-CA | installed app | pass | self-test `result_preserved_after_switch` | — |
| System locale detection when launched by LaunchServices | macOS arm64 | fr-CA system | installed app | pass | `selftest-inst4-auto.json` (start_locale fr-CA) | — |
| Quoted disclosure in context; French punctuation = formatting only; providers no score; duplicate pairs | macOS arm64 | — | source | pass | `tests/test_engine.py` | — |
| HTML escapes script-like text; self-contained; no key in exports/prefs | macOS arm64 | en, fr-CA | source + installed | pass | `tests/test_reports.py`, self-test | — |
| Offline operation (network denied by sandbox) | macOS arm64 | fr-CA | installed GUI + `tei` | pass | `selftest-offline-sandbox-fr-CA.json` | Windows |
| Word / OpenDocument / Pages extraction | macOS arm64 | — | source | pass | `tests/test_documents.py`; 45 local real files parsed without error (counts only, files not included) | — |
| PDF text layer extraction (`pdf-1`, 2026-12-18) | macOS 27.3 arm64 | — | source | pass | `tests/test_pdf.py` (28 tests on synthetic PDFs: spacing, double spacing, missing glyphs, encodings, ToUnicode, Identity-H, TeX bitmap and Type 1 built-in encodings, CJK radicals, right-to-left, object/xref streams, incremental update, damaged xref, hidden text, annotations, forms, attachments, JavaScript, signature, layers, encrypted with object streams, refusals, decompression bomb, text limit, default-report privacy); full suite (104 tests) on Python 3.9.4 and 3.12.3; real-window self-test 24/24 in en and fr-CA (`TEI_GUI_TESTS=1`) | PDFs from Word, Acrobat, InDesign and OCR software not yet tried |
| PDF text matches source | macOS 27.3 arm64 | en, fr-CA | source | pass | Chrome PDF: identical word sequence and distinct word pairs (1,058 / 934) to its source; Quartz PDF: identical non-whitespace characters; 4 Chrome PDFs: identical word sequence to PDFKit; 56-page PDF extracted in 0.33 s (test files not included) | — |
| PDF sweep against PDFKit (2026-12-18) | macOS 27.3 arm64 | many | source | pass (no crash) | 631 distinct PDFs bundled with installed software, counts only: 0 crashes; 103 no text layer, 2 encrypted, 3 too large; of 453 with text, word overlap with PDFKit ≥ 0.99 for 314 and ≥ 0.95 for 394; medians Ghostscript 0.997, pdfTeX 0.998, Quartz 0.985; all files below 0.95 carry a cause-naming limitation except 4 (letters correct, vertical layout); slowest file 4.3 s | Korean/Japanese CID fonts without `/ToUnicode` not decoded (reported); right-to-left text not reordered (reported) |
| PDF opened, analyzed and highlighted in the real window | macOS 27.3 arm64 | fr-CA | source (`.venv` Tk 8.6) | pass | scripted real-window run: invisible-text span highlighted exactly; disclosure in an annotation found; French error for a non-PDF | installed app after the next DMG rebuild |
| Cleaning (copy + log, disclosures kept) | macOS arm64 | en, fr-CA | installed app | pass | `tests/test_clean.py`, self-test | — |
| Installed-app smoke macOS/EN, macOS/fr-CA (automated self-test via `open`) | macOS 27.2.1 arm64 | en, fr-CA | DMG | pass | `docs/evidence/0.2.0-macos/` | manual Finder launch from /Applications |
| GUI responsiveness at 2 MB (multi-line and single long line) | macOS arm64 | — | source | not yet measured | — | measure (engine alone: 0.5 s for 2 MB) |
| VoiceOver (macOS) / Narrator (Windows) | — | — | — | not run | — | manual; see docs/DECISIONS.md D1 |
| Developer ID signing, hardened runtime | macOS arm64 | — | — | blocked | identity present in keychain | owner approval, then `TEI_CODESIGN_IDENTITY=… packaging/macos/build.sh` |
| Notarization + stapling; Gatekeeper | macOS arm64 | — | DMG | blocked (Gatekeeper: rejected, unsigned) | `spctl --assess` | owner approval + notarytool profile, `TEI_NOTARIZE=1` |
| Windows build, install as standard user, accented path, export, upgrade, uninstall | Windows 11 x64 | en, fr-CA | — | blocked (no Windows host) | — | push branch and run `.github/workflows/build.yml`, or `build.ps1` + `smoke.ps1` on a Windows PC |
| Authenticode signing | Windows x64 | — | — | blocked | — | certificate needed |
| SynthID research adapter end-to-end | — | — | — | experimental, not exercised | — | matching generator, tokenizer and dependencies |
| Google Docs import end-to-end | — | — | — | not exercised | unit tests only | OAuth client (docs/GOOGLE_DOCS_SETUP.md) |
