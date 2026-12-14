# Design decisions — 0.2.0

## D1. Toolkit: keep Tk/ttk (provisional)
**Decision.** Keep Python's Tk/ttk, as the handoff prefers, with presentation logic separated from Tk (`present.py`, `gui/state.py`, `gui/textindex.py`) so a toolkit change only replaces `gui/app.py` and `gui/dialogs.py`.

**Why.** No extra runtime dependency, small bundles (macOS DMG 15 MB), mature PyInstaller support, identical behaviour on macOS and Windows.

**Risk — accessibility.** Tk 8.6 exposes little to VoiceOver and Narrator. The UI compensates where it can (every control has visible text, status is text rather than colour, full keyboard operation, predictable tab order), but the screen-reader checks required by the handoff **have not been run** (they need a person with VoiceOver/Narrator; automated inspection of the accessibility tree requires a permission prompt). If they fail, the recommended path is PySide6/Qt (native accessibility on both platforms, ~3× larger bundles) or Tk 9.1+ if its accessibility support is available in the shipped Python. Recorded as blocked in the acceptance ledger.

**Tk index convention.** Tk 8.6 counts `line.column` in UTF-16 units but `+N chars` in code points. Highlighting uses `"{line}.0 + {col} chars"` with code-point columns, which is correct on Tk 8.6 and Tk 9 and is verified on every stored occurrence by the self-test (including after emoji and combining marks).

## D2. Scope extended by the owner (beyond the handoff's first release)
The handoff placed PDF/DOCX extraction and cloud access in follow-on scope. During implementation the owner asked for:
* **Direct support for Word, Pages, OpenDocument and Google Docs** — implemented with the standard library only (zip + XML; a minimal Snappy/protobuf reader for Pages IWA). PDF and OCR remain out of scope.
* **Everything in documents analyzed, with relevant details** — documents are split into parts (body, headers, footers, notes, comments, tracked deletions) whose spans are reported; structure items (tracked changes, comments, hidden text, metadata, add-ins, version history, media) are reported separately. People's names and dates are shown in the app but exported only with the explicit excerpts opt-in.
* **Google Drive** — through the Google Drive for desktop synchronized folder (no network code).
* **Google Docs** — the only network feature: on-demand OAuth (PKCE, loopback, `drive.readonly`), `.docx` export, token in memory only, download recorded in the report. The base application remains offline unless the user confirms an import.

## D3. Cleaning feature, with a fixed boundary
The owner asked for a feature to remove "AI markers or other problematic information". Implemented: sanitized **copies** with a change log and before/after digests for invisible/control characters (text smuggling, Trojan-Source style bidi overrides), lookalike letters in mixed-script words, unusual spaces, NFC, line endings, and non-body document parts. **Not implemented, by design:** removal or rewording of disclosure statements, assistant self-references or other statements about how a text was produced, and any attempt to defeat statistical watermarks. Such a feature would turn an evidence tool into a concealment tool. Legitimate uses are preserved by default (emoji joiners and flags, joining scripts, French typographic spaces).

## D4. Two report formats
The 0.1.0 JSON is kept byte-identical on the legacy CLI path. Desktop reports use a new versioned schema (`text-evidence-inspector.report` 1.0) with separate status, outcome and statistics, timezone-aware timestamps, analyzed-text and original-file digests as distinct fields, and no source text unless requested.

## D5. Digest and offsets
The analyzed text of a text file is the exact decoded content, BOM and CRLF included, so its UTF-8 bytes equal the file and both digests match. Offsets are code points into that text. Documents have an extracted analyzed text; its digest is never presented as the file digest.

## D6. Packaging
PyInstaller one-folder bundles with two executables sharing resources: `TextEvidenceInspector` (windowed GUI) and `tei` (console CLI). macOS `.app` in a DMG (arm64); Windows per-user Inno Setup installer (x64). Resources resolve relative to the package/bundle, never the working directory. Minimum macOS declared as 11.0 (first Apple Silicon release); **verified only on macOS 27.2.1**.
