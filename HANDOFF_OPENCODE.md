# Text Evidence Inspector — handoff to OpenCode

*Prepared 2026-12-16 from the state of branch `desktop-release` at commit `78b36f1`. It covers the project, the code, how to build and verify it, the rules you must keep, and the remaining work. Every command result quoted here was run on that date unless a different date is given.*

*Updated 2026-12-18: PDF analysis added (`f4141e7`); `desktop-release` pushed with owner approval; pull request [ITriskMgr/TextEvidenceInspector#1](https://github.com/ITriskMgr/TextEvidenceInspector/pull/1) opened to `main`; CI fixed and green (§7.1, §7.2).*

*Updated 2026-12-20: PR #1 merged into `main` with owner approval (merge commit `0d2959d`). Clearer result presentation added afterwards (`921e635`) and merged into `main` the same day, also with owner approval, through [ITriskMgr/TextEvidenceInspector#2](https://github.com/ITriskMgr/TextEvidenceInspector/pull/2) (merge commit `309710e`). DMG rebuilt from `f6971d1`, installed and self-tested. Nothing is tagged or released.*

> **Read this first.** This file replaces the Claude Code session as the working context for the project. The original requirements spec is [`docs/TextEvidenceInspector_Claude_Handoff.md`](docs/TextEvidenceInspector_Claude_Handoff.md). It is the contract the 0.2.0 work was built against. Do not overwrite it. This document is the *state report* that goes with it.

---

## 0. TL;DR for the next agent

| Item | State |
|---|---|
| What it is | Offline, bilingual (en / fr-CA) Python + Tk desktop app and CLI. It inspects a text passage or document for evidence of AI generation, translation or assistance: invisible characters, disclosure phrases, document structure and a keyed research watermark. It also reports the ordinary features that are often mistaken for such evidence. It **never** produces an "AI %" or an authorship verdict. |
| Version | 0.2.0 (in preparation). 0.1.0 was the imported baseline. |
| Language / deps | Python ≥ 3.9, **standard library only** at runtime. Tk 8.6 is needed for the GUI. PyInstaller is used for packaging only. |
| Branch | `desktop-release`, **pushed** to `origin/desktop-release` on 2026-12-18 and merged into `main` on 2026-12-20 through PR [#1](https://github.com/ITriskMgr/TextEvidenceInspector/pull/1) (merge commit `0d2959d`). The branch was kept. The clearer presentation of results (`921e635`) and the evidence refreshed for it were merged the same day through PR [ITriskMgr/TextEvidenceInspector#2](https://github.com/ITriskMgr/TextEvidenceInspector/pull/2) (merge commit `309710e`, same files as `50856ba`). The handoff update that records this second merge came after it, so it is only on `desktop-release` until a next PR. Local `main` was not updated and is still at the 0.1.0 baseline `3239048`. |
| Remote | `https://github.com/ITriskMgr/TextEvidenceInspector` is **public**, Apache-2.0. Anything pushed is public. |
| Tests | `106 tests OK (skipped=1)` at `921e635` (2026-12-20, local 3.12 venv and CI); it was 104 after PDF analysis and 76 before. The skipped test is the real-window GUI test. With `TEI_GUI_TESTS=1` on the 3.12 venv it reported **PASS 24/24** for both `en` and `fr-CA`. Catalog check: clean. Legacy golden diff: identical. |
| Builds | One unsigned macOS arm64 DMG exists locally (`packaging/out/macos/`, gitignored). It was rebuilt on 2026-12-20 from clean commit `f6971d1` (sha256 `39b449a4…24ba`), installed in `/Applications` and self-tested (see §7.3). CI ran on PR #1: run `50229692955` at `a5735c9` is green (tests on macOS, Windows and Ubuntu × 3.9/3.12, `macos-arm64` and `windows-x64` build jobs). Its artifacts expire 2027-03-18. Run `50250821328` at `d856220`, with the fixed Windows smoke test (§7.5), is also green and recorded in `docs/ACCEPTANCE.md`. Run `50492930867` at `244ffb9`, the last commit before the merge, is green too, as is run `50639388740` at `921e635` on PR #2. Run `50646365554` at `f6971d1` (PR #2) is green and built the Windows installer now recorded in `docs/ACCEPTANCE.md` (sha256 `d4ef0927…c404`). The DMG and that installer both include `921e635`. Run `50647960711` at `50856ba`, the last commit before the second merge, is green too. |
| Biggest open items | (1) Try the Windows installer on Windows 11 with a non-administrator account, done by a person (CI results and evidence are recorded, §8 step 3). (2) Signing and notarization, after owner approval. (3) VoiceOver and Narrator accessibility checks, done by a person. (4) Google Docs end-to-end test with a real OAuth client. (5) SynthID adapter, which is still experimental. |

---

## 1. Owner, repository and ground rules

### 1.1 Rules that carry over

Items 1–3 and 6–8 come from the owner or the spec. The spec §7 and the launch prompt say "Do not publish externally" and require owner authorization for releases, notarization and signing. Items 4 and 5 are recommendations drawn from how the previous sessions worked.


1. **Public repository.** Never commit research keys, users' input texts, reports produced from real documents, OAuth client files, tokens or other credentials. `.gitignore` already excludes `report*.json`, `bundle/`, `*.dmg`, `packaging/out/`, `.venv/`.
2. **No external publishing without explicit owner approval.** This covers GitHub releases, tags that trigger release builds, notarization submissions, uploads and Google OAuth verification submissions. The CI workflow is designed never to publish.
3. **No signing or notarization without explicit owner approval.** A Developer ID identity is present in the owner's keychain. Do not use it on your own initiative.
4. **Ask before pushing or opening PRs** (recommended). The repo is public, so a push publishes. The owner approved pushing `desktop-release` and opening PR #1 on 2026-12-18; that approval does not cover later pushes. The owner approved merging PR #1, then PR #2, on 2026-12-20; neither approval covers later merges.
5. **Attribution** (recommended). The earlier commits carry a Claude co-author trailer. Don't continue it; use OpenCode's own convention or none, as the owner prefers.
6. **Fixed product boundary (DECISIONS D3).** The "Clean a copy" feature must **never** remove or reword disclosure statements ("generated with ChatGPT"…), assistant self-references or other statements about how a text was produced. It must never try to defeat statistical watermarks. Requests to extend the cleaner in that direction should be declined. This is an evidence tool, not a concealment tool.
7. **Evidence wording.** Never emit an overall "percentage written by AI", a misconduct judgment, or a provider identification inferred from typography. Provider checks (OpenAI, Anthropic, Google) stay `untested` with **no score** until a real production verification exists.
8. **Scope extensions approved by the owner (DECISIONS D2):** direct `.docx`/`.odt`/`.pages` support, Google Drive for desktop folders, Google Docs import (the only network feature, on explicit request). PDF text layer added on 2026-12-17 (DECISIONS D7). **Still out of scope:** OCR and decrypting encrypted PDFs.

### 1.2 Bilingual requirement

Everything the user sees exists in **English (`en`)** and **Canadian French (`fr-CA`)** with matching message IDs. User guides are bilingual. Disclosure detection runs in both languages **whatever the interface language** is. French copy is pending a final review by the owner. Write natural Québec/Canadian French, not machine-literal French.

---

## 2. Local environment (owner's Mac)

| Thing | Detail |
|---|---|
| Project root | The repository root (an external volume on the owner's Mac). |
| Default `python3` | **Homebrew Python 3.15.2 — it has no `_tkinter`.** Tests pass, but the GUI cannot start with it. `python3 inspector.py` (GUI mode) fails on this machine. |
| GUI-capable Python | `.venv/bin/python` (Python 3.12.3 from python.org, Tk 8.6). Also available: `/Library/Frameworks/Python.framework/Versions/{3.9,3.10,3.11,3.12}`. |
| `.venv/` | Untracked dev venv based on python.org 3.12. It only contains build tools (macholib etc.). No runtime deps are needed. Recreate with `/Library/Frameworks/Python.framework/Versions/3.12/bin/python3 -m venv .venv`. |
| `packaging/out/` | Untracked build output: `macos/` (DMG, `dist/`, `build/`, `pyinstaller.log`, `manifest.json`, `SHA256SUMS`) and `venv-macos/` (build venv created by `build.sh`). Safe to delete; `build.sh` recreates it. |
| `TextEvidenceInspector.zip` | Untracked original 0.1.0 source archive the owner supplied. Its contents were imported in commit `3239048`. Keep it, don't commit it. |
| `__pycache__/`, `.DS_Store` | Noise; ignored. |
| `gh` CLI | Authenticated as `ITriskMgr` (per previous session notes). |
| OS | macOS 27.2.1, Apple Silicon (arm64). No Windows host is available locally. |

---

## 3. Git history

```
309710e  Merge pull request #2 from ITriskMgr/desktop-release              (origin/main)
50856ba  Refresh the Windows evidence for the new presentation
56628b4  Refresh the macOS evidence for the new presentation
f6971d1  Update the handoff: PR #1 merged, PR #2 open
921e635  Present results more clearly in the report and the window
0d2959d  Merge pull request #1 from ITriskMgr/desktop-release
244ffb9  Refresh the macOS evidence from a clean 0.2.0 DMG
0f3a893  Add the Windows CI evidence for 0.2.0
14113f7  Record the Windows CI results in the acceptance ledger
d856220  Make the Windows smoke test fail on real failures
14a48fe  Update the handoff: branch pushed, PR #1 open, CI green
a5735c9  CI: test Python 3.9 on Ubuntu 24.04 and stop cancelling sibling jobs
f3e44e2  Make the legacy CLI golden tests pass on Windows
268f92f  CI: run macOS jobs on macos-latest
0b3755d  Fix links after moving the handoff to the repository root
f4141e7  Add PDF text-layer analysis
5db277e  Add OpenCode handoff document and AGENTS.md
78b36f1  Add packaging, bilingual documentation and acceptance evidence
654e13f  Add bilingual desktop engine, document extraction, reports and GUI
3239048  Import Text Evidence Inspector 0.1.0 baseline                     (local main)
```

* `3239048`: the original 0.1.0 prototype: `inspector.py` (single file, Tk window showing raw JSON), `test_inspector.py` (7 tests), `examples/`, plus the spec docs and the marker catalogue.
* `654e13f`: the `textevidence/` package, tests, locale catalogs, tools.
* `78b36f1`: packaging, CI workflow, bilingual docs, acceptance evidence, and two small GUI fixes: the self-test no longer persists the locale preference, and it guards `print` when a windowed Windows build has no stdout.

The working tree was clean at the start of this handoff. Commits after `78b36f1` were made from 2026-12-18 on; `desktop-release` is in sync with `origin/desktop-release`.

---

## 4. Architecture

```
inspector.py                 0.1.0-compatible entry point (re-exports legacy API; __main__ → cli.main)
textevidence/
  __init__.py                APP_NAME, APP_VERSION="0.2.0", REPORT_SCHEMA, REPORT_SCHEMA_VERSION="1.0"
  __main__.py                python -m textevidence → cli.main
  cli.py                     argparse; routes to legacy path, desktop-report path, GUI or --self-test
  legacy.py                  0.1.0 engine kept VERBATIM (WordPair-HMAC-v1, disclosures, SynthID adapter)
  engine.py                  desktop engine: AnalysisRequest → analyze() → AnalysisResult (pure, no GUI/ML)
  model.py                   frozen dataclasses + stable codes (statuses, outcomes, method ids)
  inputs.py                  SourceText, validation (2,000,000-byte cap, UTF-8, BOM/CRLF), load_file, from_text…
  chars.py                   code-point inventory: invisible/format/space/bidi/tag chars, mixed-script words, NFC map
  disclosures.py             bilingual regex rules for disclosure/workflow phrases + quote/negation context
  clean.py                   "Clean a copy": sanitized text + change log (see boundary in §1.1.6)
  report.py                  versioned JSON + self-contained HTML from ONE AnalysisResult
  present.py                 locale-aware presentation helpers shared by GUI and HTML
  i18n.py                    catalogs, Translator, normalize_locale; LOCALES = ("en", "fr-CA")
  syslocale.py               OS UI-language detection (macOS / Windows)
  prefs.py                   persists ONLY the interface locale
  resources.py               bundled resources resolved relative to the package (never CWD); config_dir()
  export.py                  atomic_write_text (temp file in target dir + rename)
  gdrive.py                  Google Drive for desktop folder detection (no network)
  locales/en.json, fr-CA.json   565 message IDs each
  data/examples/             bundled examples (marked, control, mixed, example.key, structure_sample.docx)
  data/help/en.txt, fr-CA.txt   offline help
  documents/
    __init__.py              Extraction/Part/StructureItem/MetadataField, detect_format, extract, safe_xml
    ooxml.py                 .docx: parts, tracked changes, comments, hidden text, content controls, fields, metadata
    odf.py                   .odt equivalent
    pdf.py                   .pdf text layer: xref/object streams, filters, fonts and ToUnicode, glyph-position spacing, hidden text, annotations, forms, attachments, JS, signatures (DECISIONS D7)
    pages.py                 .pages (current IWA) and Pages '09 XML
    iwa.py                   minimal Snappy + protobuf reader for IWA
    aiterms.py               patterns flagging metadata that names an AI tool
    gdocs.py                 Google Docs import: OAuth PKCE, loopback 127.0.0.1, drive.readonly, export .docx
  gui/
    app.py                   Tk/ttk App (≈985 lines): menus, editor, findings trees, detail, export, locale switch
    dialogs.py               cleaner, research settings (keys, SynthID, OAuth client import), Google Docs, help
    state.py                 toolkit-independent Session: origin, dirty flag, GENERATION counter, stale results
    textindex.py             code-point offset → Tk index ("{line}.0 + {col} chars")
    selftest.py              automated real-window smoke test (hidden --self-test DIR [--lang])
tests/                       unittest suite (see §6), golden/ (legacy CLI goldens), fixtures/ (docx/odt/pages); PDFs are built in code by tests/pdfbuild.py
tools/                       check_catalogs.py, make_fixtures.py, escape_invisibles.py, catalog_additions.py (provenance only)
packaging/                   PyInstaller spec, entry.py, macOS build.sh, Windows build.ps1/installer.iss/smoke.ps1
.github/workflows/build.yml  tests matrix + native macOS/Windows builds + installed-app smoke
docs/                        user guides (en/fr-CA), CLI, decisions, acceptance ledger, release notes, evidence/
examples/                    0.1.0 examples (kept for legacy tests/goldens; duplicated in textevidence/data/examples)
test_inspector.py            the 7 original 0.1.0 tests (must keep passing)
```

### 4.1 Data flow

1. **Input** → `inputs.SourceText` (`@dataclass(frozen=True)`). Fields: `text`, `kind` (`paste|file|example|edited_file|edited_example|cleaned|…`), `name` (basename only, never a full path), `file_bytes`, `file_sha256`, `bom`, `line_endings`, `storage` (`local|google_drive_for_desktop|google_docs_export|bundled_example|none`), `document` (an `Extraction` for docx/odt/pages/gdoc), `network_used`.
2. **Analysis** → `engine.analyze(AnalysisRequest, cancel=callable)`:
   * validates the text, builds an NFC copy with an offset map;
   * runs, in order: `document.structure`, `format.unicode-inventory`, `disclosure.phrases`, `keyed.wordpair-hmac`, `keyed.synthid-text`, then the three `provider.*` stubs;
   * tags findings with the document part they fall in; numbers them `F1…`;
   * returns a frozen `AnalysisResult` (uuid, tz-aware timestamp, SHA-256 of the analyzed UTF-8 bytes, methods, findings, settings). **The key is never stored** in the result.
   * `cancel()` is polled in long loops and raises `model.Cancelled`.
3. **Presentation**: `present.py` + `i18n.Translator` localize stable codes at the boundary. Codes stay English and locale-independent.
4. **Output**: `report.build_json` / `to_json_text` / `render_html` all take the **same** `AnalysisResult`. Excerpts, the file name, metadata values and people's names are included only when `include_excerpts=True`.

### 4.2 Status model (model.py)

* Statuses: `completed`, `untested`, `unavailable`, `insufficient_input`, `failed`, `cancelled`.
* Outcomes (keyed tests only): `signal_detected`, `threshold_not_reached`.
* Kinds: `observation`, `keyed_test`, `provider_check`.
* Method IDs: `document.structure`, `format.unicode-inventory`, `disclosure.phrases`, `keyed.wordpair-hmac`, `keyed.synthid-text`, `provider.openai`, `provider.anthropic`, `provider.google`.
* `MAX_STORED_OCCURRENCES = 10_000` per finding (the count stays exact; `truncated` flags it).
* Statistics contain **only values actually computed**. WordPair and SynthID statistics are different types (Hoeffding upper bound vs p-value) and must never be merged.

### 4.3 WordPair-HMAC-v1 (research key test)

Defined in `legacy.py`, reused by the engine. Rules: NFC, case folding, deduplicated adjacent word pairs, HMAC of the pair with the key, "green" = high bit. Eligibility needs ≥ 40 distinct pairs. Detection is when the one-sided Hoeffding upper bound is ≤ 0.001, reported as `log10_tail_upper_bound`. Fixture facts the tests pin: the marked example with `example.key` gives **238/238** green pairs; the control gives **123/246**; the wrong key on the marked text stays below threshold. A public **demonstration key** is bundled (`--demo-key`) and labelled as such.

### 4.4 GUI state and stale results (gui/state.py)

Every edit of the passage or any analysis setting bumps `Session.generation`. A worker result is accepted only if it was produced for the current generation, so late results after an edit or cancel are discarded. Export is refused for stale results. Highlights map code-point offsets to Tk indices with `"{line}.0 + {col} chars"`, which is correct on Tk 8.6 and 9 after emoji and combining marks. The self-test verifies every stored occurrence.

### 4.5 Two report formats (DECISIONS D4)

* **Legacy JSON** (0.1.0, `"version": "0.1.0"`): produced when a `.txt` file is given without any new option. It must stay **byte-identical**; it is pinned by `tests/golden/*.json` and `tests/test_legacy_cli.py`. Errors: `Inspection failed: …` on stderr, exit 2.
* **Desktop report** `schema: text-evidence-inspector.report`, `schema_version: 1.0`. Top-level keys: `schema, schema_version, application, analysis_id, generated_at, input, settings, methods, findings, document_metadata, limitations, excerpts_included`. `input` includes `analyzed_text_sha256`, `original_file_sha256` (kept separate and never substituted for each other), `digest_scope`, `offset_convention` (zero-based code points, end exclusive), `byte_order_mark`, `line_endings`, `storage`, `network_used`, `document_parts`. Full field guide: [`docs/CLI.md`](docs/CLI.md).

### 4.6 CLI routing (cli.py)

* `--self-test DIR` (hidden) → `gui.selftest.run_self_test`.
* No file and no `--gdoc` → GUI.
* A document input (`.docx/.odt/.pages`) **or** any new option (`--format json|html`, `--clean`, `--gdoc`, `--demo-key`, `--key-label`, `--include-excerpts`, `-o`) → desktop engine and the new schema.
* Otherwise → legacy path, unchanged.

### 4.7 Network boundary

The base app is fully offline: no telemetry, no update checks, no model downloads, no document history. The **only** network code is `documents/gdocs.py`. `gui/dialogs.py` is also exempt from the hygiene test; it calls `gdocs.import_document` with `webbrowser.open` for sign-in. `tests/test_source_hygiene.py` enforces this: `urllib.request` and `http.client` are forbidden elsewhere in `textevidence/`. The OAuth token is held in memory only. The client file is copied to the config dir (`~/Library/Application Support/TextEvidenceInspector/` or `%APPDATA%\TextEvidenceInspector\`) or given through `TEI_GOOGLE_CLIENT_FILE`.

### 4.8 Packaging (DECISIONS D6)

PyInstaller one-folder bundle with **two executables sharing resources**: `TextEvidenceInspector` (windowed GUI) and `tei` (console CLI). Both use `packaging/entry.py`, which strips macOS `-psn_` arguments and calls `cli.main`. macOS: `.app` inside a DMG, bundle id `io.github.itriskmgr.textevidenceinspector`, `LSMinimumSystemVersion 11.0`, verified only on 27.2.1 and 27.3. Windows: per-user Inno Setup installer (`PrivilegesRequired=lowest`, installs to `%LOCALAPPDATA%\Programs\Text Evidence Inspector`, fixed `AppId` GUID in `installer.iss`; don't change it or upgrades break). Heavy ML packages are excluded in the spec.

---

## 5. Command cheat-sheet (verified 2026-12-16 unless marked)

Use `.venv/bin/python` for anything touching Tk. Plain `python3` (3.15, no Tk) is fine for non-GUI work.

```bash
# Full test suite (106 tests; 1 GUI test skipped unless TEI_GUI_TESTS=1)
.venv/bin/python -m unittest -v
```

```bash
# Real-window GUI tests (opens Tk windows; reported PASS 24/24)
TEI_GUI_TESTS=1 .venv/bin/python -m unittest tests.test_gui_state
```

```bash
# The 7 original 0.1.0 tests
python3 -m unittest test_inspector
```

```bash
# Catalog parity and usage check (prints nothing and exits 0 when clean)
python3 tools/check_catalogs.py
```

```bash
# Legacy CLI must match the golden byte for byte
python3 inspector.py examples/marked.txt --key-file examples/example.key | diff - tests/golden/marked_key.json
```

```bash
# Launch the desktop app from source
.venv/bin/python inspector.py
```

```bash
# Desktop report, JSON and HTML
python3 inspector.py examples/marked.txt --demo-key --format json
```

```bash
python3 -m textevidence tests/fixtures/structure_sample.docx --format html --lang fr-CA -o /tmp/report.html --force
```

```bash
# Automated self-test of the real window (same as the installed-app evidence)
.venv/bin/python -m textevidence --self-test /tmp/tei-selftest --lang fr-CA
```

```bash
# NOT RUN on 2026-12-16. Rewrites tracked files: tests/fixtures/structure_sample.docx, sample.odt,
# sample.pages and textevidence/data/examples/structure_sample.docx. Only when changing extractors deliberately.
python3 tools/make_fixtures.py
```

```bash
# macOS build: tests + PyInstaller + ad-hoc sign + DMG + manifest (last run 2026-12-20)
packaging/macos/build.sh
```

Windows (not yet executed anywhere):

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
powershell -ExecutionPolicy Bypass -File packaging\windows\smoke.ps1 -Setup packaging\out\windows\TextEvidenceInspector-0.2.0-windows-x64-setup.exe
```

### Environment variables

| Variable | Used by | Meaning |
|---|---|---|
| `TEI_GUI_TESTS=1` | `tests/test_gui_state.py` | Run the real-window GUI test |
| `TEI_GOOGLE_CLIENT_FILE` | `documents/gdocs.py` | Path to a Google OAuth *Desktop app* client JSON |
| `PYTHON` | `build.sh`, `build.ps1` | Interpreter for the build venv (default: python.org 3.12) |
| `TEI_TARGET_ARCH` | spec, `build.sh` | `arm64` (default), `x86_64`, `universal2` |
| `TEI_CODESIGN_IDENTITY` | `build.sh` | "Developer ID Application: …": sign with hardened runtime. **Owner approval required.** |
| `TEI_NOTARIZE=1` + `TEI_NOTARY_PROFILE` | `build.sh` | Submit to Apple notarization and staple. **Owner approval required.** |
| `TEI_SIGN_CERT_SHA1` | `build.ps1` | Authenticode certificate thumbprint (signtool). **Owner approval required.** |

---

## 6. Tests and enforced invariants

| File | Covers |
|---|---|
| `test_inspector.py` | The 7 original 0.1.0 tests. They must always pass. |
| `tests/test_engine.py` | Fixture counts (238/238, 123/246), wrong key and no key, duplicate pairs and insufficient input (no statistic), providers untested with no score, quoted disclosure in context, both-language disclosures whatever the UI language, negation hint, French punctuation as formatting only, offsets after emoji/combining marks, decomposed disclosure mapped to original offsets, BOM flag, mixed-script word, determinism, cancel, key absent from result, large-input performance |
| `tests/test_legacy_cli.py` | Byte-identical legacy output against 4 goldens; error prefix and exit 2 |
| `tests/test_inputs.py` | 2,000,000 bytes accepted, +1 rejected; malformed UTF-8, BOM, CRLF, non-ASCII paths, empty input, read failure |
| `tests/test_documents.py` | docx parts and structure, comment disclosure attributed to the comments part, odt, Pages IWA, Snappy copy ops, rejection of DTDs and bad packages, no duplicated `mc:Fallback` text |
| `tests/test_pdf.py` | PDF text: spacing and line breaks, WinAnsi/Differences/glyph names, Type0 + ToUnicode (surrogates, ligatures, unmapped glyphs), form XObjects and inline images, invisible/transparent/white/tiny/off-page spans, annotations as comments part, form fields, attachments, JavaScript, signatures, layers, object + xref streams with predictor, incremental update, damaged xref, encrypted/invalid/no-text refusals, cycles, decompression bomb, locale strings for every PDF code |
| `tests/test_reports.py` | JSON contract, excerpts and personal data only on opt-in, HTML escaping and self-containment, locale changes presentation but not numbers, failed atomic write leaves nothing |
| `tests/test_clean.py` | Removes smuggling characters but keeps legitimate uses, never removes disclosures, log records changes and scope, NFC and line endings, document body only |
| `tests/test_i18n.py` | Catalog parity, placeholders and usage; glossary terms from the spec; plurals and numbers; locale detection fallback |
| `tests/test_gdocs.py` | Reference parsing, `.gdoc` shortcut, PKCE and authorization URL, unconfigured client (no network) |
| `tests/test_gui_state.py` | Generations and staleness, snapshot kinds, Tk index uses code-point columns; plus the real-window self-test in `en` and `fr-CA` when `TEI_GUI_TESTS=1` |
| `tests/test_source_hygiene.py` | **No literal invisible, space-separator or combining characters with code points above 127 in any `.py` file** (use `\uXXXX` escapes; `tools/escape_invisibles.py` fixes files). **No network imports outside `gdocs.py` and `gui/dialogs.py`.** |

Invariants to preserve whenever you change code:

1. Legacy CLI output byte-identical (`tests/golden/`). If you must touch `legacy.py`, don't.
2. Resources resolve through `resources.py`, never the CWD. Verified 2026-12-16: running the suite from another directory passes everything under `tests/`. The only failures are the 3 file-based tests in the original `test_inspector.py`, which open `examples/*.txt` relative to the CWD. That is inherited 0.1.0 behaviour, so run the suite from the repo root.
3. Keys are never written to results, reports, logs or prefs. Only `prefs.save_locale` persists anything.
4. Both catalogs keep identical IDs and placeholders. Add new strings to **both** `locales/en.json` and `locales/fr-CA.json`, then run `tools/check_catalogs.py`.
5. Analyzed-text digest and original-file digest stay separate fields. For an unedited UTF-8 `.txt` they are equal: BOM and CRLF bytes are included in the analyzed text (DECISIONS D5).
6. Offsets are Unicode code points into the analyzed text. Convert to toolkit indices only in `gui/textindex.py`.
7. Exports bind to one current result. Stale results cannot be exported.
8. No new runtime dependencies. The core must keep working without the GUI or ML packages. SynthID dependencies (`torch`, `transformers`, `synthid_text`) are imported lazily and are excluded from the bundle.

---

## 7. Known issues and loose ends found during this handoff

1. **Resolved 2026-12-18: `desktop-release` is on GitHub.** PR #1 (`0d2959d`) and PR #2 (`309710e`) were merged into `main` on 2026-12-20.
2. **Resolved 2026-12-18: CI runs on PR #1 and is green** (run `50229692955`). Three fixes were needed: `macos-14` runners are retired, so macOS jobs use `macos-latest` (`268f92f`); on Windows, Git converted the example inputs to CRLF and stdout used the console code page, so `.gitattributes` pins test data and the legacy test asks for UTF-8 (`f3e44e2`); setup-python has no 3.9 for Ubuntu 26.04 (`ubuntu-latest`), so 3.9 runs on `ubuntu-24.04` and `fail-fast` is off (`a5735c9`). Background, still true: `.github/workflows/build.yml` triggers only on `pull_request`, `v*` tags and `workflow_dispatch`. A plain branch push does **not** trigger it, and neither did the two merges into `main`. Since the first merge, the workflow file is on `main`, so `workflow_dispatch` can also start a run by hand. Don't push a `v*` tag just to get a CI run.
3. **Resolved: the DMG is built from a clean tree** (2026-12-19, then 2026-12-20 to include `921e635`). `docs/evidence/0.2.0-macos/manifest.json` records `git_commit f6971d1`, `git_dirty: false` and sha `39b449a4…24ba`; the self-test results there come from that DMG. Rebuild after any later code change, and for the actual release (it embeds `README.md` and the quickstarts). Earlier DMGs and apps are kept locally in `packaging/out/macos-previous/` and `packaging/out/macos-previous-0f3a893/` (gitignored).
4. **Dangling reference:** `packaging/requirements-build.txt` says "see docs/RELEASE_MANIFEST.md", but that file does not exist. Either create it from the manifest JSON or point the comment at `docs/evidence/0.2.0-macos/manifest.json`.
5. **Fixed 2026-12-18 (`d856220`) and confirmed by CI run 50250821328: `packaging/windows/smoke.ps1` did not fail on a failed self-test.** It printed the `"passed"` line without checking it and ignored `tei.exe` exit codes. It now stops with an error on any non-zero exit code (installer, `tei.exe`, self-test, uninstaller), a missing or invalid output, or a self-test whose `passed` is not true; it never reads a stale result and waits up to 30 s for the uninstaller. The file is ASCII-only so Windows PowerShell 5.1 builds the accented path correctly. The results are recorded in `docs/ACCEPTANCE.md`.
6. **Interpreter trap:** the README says `python3 inspector.py` launches the GUI. On this Mac `python3` is Homebrew 3.15 without Tk. Consider a README note ("use a python.org build or Homebrew `python-tk`"). The README already mentions `python-tk`.
7. **Duplicated examples:** `examples/` (legacy, used by goldens and `test_inspector.py`) and `textevidence/data/examples/` (bundled). Keep them in sync or leave both as they are. Don't delete `examples/`.
8. **GUI responsiveness at 2 MB** has not been measured. The engine alone takes about 0.5 s for 2 MB.
9. **Accessibility risk (DECISIONS D1):** Tk 8.6 exposes little to VoiceOver and Narrator. If the manual checks fail, the documented fallback is PySide6/Qt (only `gui/app.py` and `gui/dialogs.py` would be replaced; the presentation logic is already toolkit-independent) or Tk 9.1+ if it is available in the shipped Python. That would be a decision for the owner.

---

## 8. Remaining work (prioritised)

Taken from the open and blocked rows of [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md), plus the issues above. "Owner" means explicit owner approval is needed before acting.

| # | Task | How | Needs |
|---|---|---|---|
| 1 | Fix the small loose ends | §7 items 4 and 6 (items 2 and 5 are done) | — |
| 2 | ~~Push `desktop-release`, open a PR to `main` and merge it~~ | **Done**: PR [#1](https://github.com/ITriskMgr/TextEvidenceInspector/pull/1) opened 2026-12-18, merged 2026-12-20; PR [ITriskMgr/TextEvidenceInspector#2](https://github.com/ITriskMgr/TextEvidenceInspector/pull/2) merged 2026-12-20 | — |
| 3 | First CI run: tests on macOS/Windows/Ubuntu × 3.9/3.12, macOS build + self-test, **Windows build + install/upgrade/uninstall smoke** | **Done**: run `50250821328` (2026-12-18) with the fixed `smoke.ps1` (§7.5), then run `50646365554` (2026-12-20) with the new presentation, recorded in `docs/ACCEPTANCE.md` with evidence in `docs/evidence/0.2.0-windows/`. Not covered: Windows 11, a non-administrator account, a Start menu launch | step 2 |
| 4 | ~~Rebuild the macOS DMG from a clean HEAD and refresh the evidence~~ | **Done 2026-12-20** from `f6971d1`. Repeat the same way after any later code change: `git status` clean → `packaging/macos/build.sh`. Install to `/Applications`, run `--self-test` in en and fr-CA (see the CI job for the `open -W -n … --args --self-test` form), copy the results into `docs/evidence/0.2.0-macos/` | — |
| 5 | Manual Finder launch from `/Applications`; cancelled file dialog; GUI save-failure path | Manual checks; record them in the ledger | Owner (manual) |
| 6 | Measure GUI responsiveness at 2 MB (multi-line and one long line) | Paste or open a 2,000,000-byte file in the GUI; time to results; check that the UI stays responsive | — |
| 7 | VoiceOver (macOS) and Narrator (Windows) checks | A person with a screen reader. Navigate findings and file selection. Possibly the toolkit decision in §7.9 | Owner (manual) |
| 8 | Developer ID signing + hardened runtime | `TEI_CODESIGN_IDENTITY="Developer ID Application: …" packaging/macos/build.sh` | **Owner** |
| 9 | Notarization + stapling; Gatekeeper `spctl --assess` | `TEI_NOTARIZE=1 TEI_NOTARY_PROFILE=<profile>` plus step 8 | **Owner** + notarytool profile |
| 10 | Authenticode signing (Windows) | `TEI_SIGN_CERT_SHA1=<thumbprint>` with `build.ps1`, or CI secrets | **Owner** + certificate |
| 11 | Google Docs import end to end | Owner creates an OAuth *Desktop app* client ([`docs/GOOGLE_DOCS_SETUP.md`](docs/GOOGLE_DOCS_SETUP.md)); import a test doc; record the result | Owner (Google account) |
| 12 | SynthID adapter end to end | Matching generator, tokenizer and `synthid_text` env. Verify a marked, an unmarked and a mismatched config; pin versions. Until then it stays labelled **experimental** | Research environment |
| 13 | French copy review | Owner reviews `textevidence/locales/fr-CA.json`, `data/help/fr-CA.txt`, `docs/*.fr-CA.md` | Owner |
| 13b | PDF extraction on more producers | Run `tei FILE.pdf --format json` on PDFs from Word, Acrobat, InDesign and OCR software; compare the word sequence with the visible page and record counts only in the ledger (LaTeX, Ghostscript, Quartz and Chrome are covered, DECISIONS D7) | — |
| 13c | PDF: open files off the UI thread | `App.open_path` extracts on the Tk thread (as for .docx). A very large PDF can freeze the window for up to about 4 s (text-limit refusal) and, for a hostile file, up to about 11 s (operator limit). Move `inputs.load_file` to a worker thread with a busy indicator | — |
| 13d | PDF: right-to-left order and CJK collections | Visual-to-logical reordering for Hebrew/Arabic lines; optional Adobe-Japan1/Korea1 CID-to-Unicode tables. Both are reported as limitations today | Owner decision (size of tables) |
| 14 | Release 0.2.0 | Only after the steps above and owner sign-off: finalise `docs/RELEASE_NOTES.md`, tag, release | **Owner** |

The ledger convention to keep: "pass" only for checks actually executed, with evidence paths. Distinguish *built*, *smoke-tested*, *signed*, and *ready for public distribution*.

---

## 9. Documentation map

| Doc | Purpose |
|---|---|
| [`README.md`](README.md) | Overview, install table, run from source, build, privacy |
| [`docs/QUICKSTART.en.md`](docs/QUICKSTART.en.md) / [`docs/QUICKSTART.fr-CA.md`](docs/QUICKSTART.fr-CA.md) | End-user quick starts |
| [`docs/CLI.md`](docs/CLI.md) | Every CLI option, legacy vs new format, JSON field guide (bilingual) |
| [`docs/GOOGLE_DOCS_SETUP.md`](docs/GOOGLE_DOCS_SETUP.md) | OAuth client setup for Google Docs import (bilingual) |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | D1 toolkit/accessibility, D2 owner scope extensions, D3 cleaner boundary, D4 report formats, D5 digests/offsets, D6 packaging |
| [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md) | Acceptance ledger. Update it with every verified check |
| [`docs/RELEASE_NOTES.md`](docs/RELEASE_NOTES.md) | 0.2.0 notes (in preparation) |
| [`docs/TextEvidenceInspector_Claude_Handoff.md`](docs/TextEvidenceInspector_Claude_Handoff.md) | **Original requirements spec** for 0.2.0 (sections 1–8 with acceptance criteria) |
| [`docs/TextEvidenceInspector_Claude_Launch.md`](docs/TextEvidenceInspector_Claude_Launch.md) | The launch prompt originally used. Historical |
| [`docs/TextEvidenceInspector_Marker_Catalogue.md`](docs/TextEvidenceInspector_Marker_Catalogue.md) | Reference catalogue of evidence markers; findings cite its entry numbers through `catalogue_refs` |
| `docs/evidence/0.2.0-macos/` | Installed-app self-test JSONs, manifest, checksum for the existing DMG |

---

## 10. How OpenCode loads this

OpenCode loads `AGENTS.md` from the project root at startup. It does **not** read files in `docs/` unless they are listed. This repo now has a short root [`AGENTS.md`](AGENTS.md): the core rules, plus a pointer telling the agent to read this document first. Keep it short and keep it in step with §1 and §6 when rules change.

Not used, on purpose: listing this file in `opencode.json` under `"instructions"` would inject the whole document into every session.

---

## 11. First session checklist for OpenCode

1. `git status -sb` and `git log --oneline -3`: expect a clean `desktop-release` in sync with `origin/desktop-release`. PR #1 and PR #2 are merged and no PR is open. The only content difference between `desktop-release` and `origin/main` is the handoff update made after the second merge.
2. `.venv/bin/python -m unittest`: expect `106 tests … OK (skipped=1)`.
3. `python3 tools/check_catalogs.py`: expect no output, exit 0.
4. Read `docs/DECISIONS.md` and `docs/ACCEPTANCE.md`.
5. Ask the owner which item of §8 to start with. Items 1 and 6 need no approval. Items 2, 3 and 4 are done; every further push, pull request or merge needs the owner.
