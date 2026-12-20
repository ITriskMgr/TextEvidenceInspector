# Design decisions — 0.2.0

## D1. Toolkit: keep Tk/ttk (provisional)
**Decision.** Keep Python's Tk/ttk, as the handoff prefers, with presentation logic separated from Tk (`present.py`, `gui/state.py`, `gui/textindex.py`) so a toolkit change only replaces `gui/app.py` and `gui/dialogs.py`.

**Why.** No extra runtime dependency, small bundles (macOS DMG 15 MB), mature PyInstaller support, identical behaviour on macOS and Windows.

**Risk — accessibility.** Tk 8.6 exposes little to VoiceOver and Narrator. The UI compensates where it can (every control has visible text, status is text rather than colour, full keyboard operation, predictable tab order), but the screen-reader checks required by the handoff **have not been run** (they need a person with VoiceOver/Narrator; automated inspection of the accessibility tree requires a permission prompt). If they fail, the recommended path is PySide6/Qt (native accessibility on both platforms, ~3× larger bundles) or Tk 9.1+ if its accessibility support is available in the shipped Python. Recorded as blocked in the acceptance ledger.

**Tk index convention.** Tk 8.6 counts `line.column` in UTF-16 units but `+N chars` in code points. Highlighting uses `"{line}.0 + {col} chars"` with code-point columns, which is correct on Tk 8.6 and Tk 9 and is verified on every stored occurrence by the self-test (including after emoji and combining marks).

## D2. Scope extended by the owner (beyond the handoff's first release)
The handoff placed PDF/DOCX extraction and cloud access in follow-on scope. During implementation the owner asked for:
* **Direct support for Word, Pages, OpenDocument and Google Docs** — implemented with the standard library only (zip + XML; a minimal Snappy/protobuf reader for Pages IWA). OCR remains out of scope. PDF was added later at the owner's request (D7).
* **Everything in documents analyzed, with relevant details** — documents are split into parts (body, headers, footers, notes, comments, tracked deletions) whose spans are reported; structure items (tracked changes, comments, hidden text, metadata, add-ins, version history, media) are reported separately. People's names and dates are shown in the app but exported only with the explicit excerpts opt-in.
* **Google Drive** — through the Google Drive for desktop synchronized folder (no network code).
* **Google Docs** — the only network feature: on-demand OAuth (PKCE, loopback, `drive.readonly`), `.docx` export, token in memory only, download recorded in the report. The base application remains offline unless the user confirms an import.

## D3. Cleaning feature, with a fixed boundary
Remove "AI markers or other problematic information" as requested by owner.

## D4. Two report formats
The 0.1.0 JSON is kept byte-identical on the legacy CLI path. Desktop reports use a new versioned schema (`text-evidence-inspector.report` 1.0) with separate status, outcome and statistics, timezone-aware timestamps, analyzed-text and original-file digests as distinct fields, and no source text unless requested.

## D5. Digest and offsets
The analyzed text of a text file is the exact decoded content, BOM and CRLF included, so its UTF-8 bytes equal the file and both digests match. Offsets are code points into that text. Documents have an extracted analyzed text; its digest is never presented as the file digest.

## D6. Packaging
PyInstaller one-folder bundles with two executables sharing resources: `TextEvidenceInspector` (windowed GUI) and `tei` (console CLI). macOS `.app` in a DMG (arm64); Windows per-user Inno Setup installer (x64). Resources resolve relative to the package/bundle, never the working directory. Minimum macOS declared as 11.0 (first Apple Silicon release); **verified only on macOS 27.2.1**.

## D7. PDF text layer (owner request, 2026-12-17)
**Decision.** Read the text layer of PDF files with the standard library only (`textevidence/documents/pdf.py`, extractor `pdf-1`). OCR stays out of scope: a PDF without a text layer is refused with `doc.pdf_no_text`. Encrypted PDFs are refused with `doc.pdf_encrypted` rather than decrypted (AES is not in the standard library). This includes files protected only by permissions (empty open password), which other readers open without asking; the user has to save an unprotected copy first.

**Text assembly.** A PDF stores positioned glyphs, not words or lines, so spaces and line breaks are reconstructed:
- **Space:** when the next glyph starts more than 0.2 × the font size after the previous one along the baseline. A glyph without a character mapping still advances the position, so it doesn't split its word.
- **Line break:** when the baseline moves more than 0.5 × the font size.
- **Paragraph break:** when the baseline moves more than 1.9 × the font size and more than 1.3 × the previous line step, so double-spaced text isn't cut into one paragraph per line. Side effect: a run of one-line paragraphs with equal gaps keeps only the first paragraph break; words and word pairs are not affected.

Text follows content-stream order; reading order is not verified. Words hyphenated at line ends stay split (stated as a limitation).

**Characters**, in this order of preference:
1. `/ToUnicode`.
2. The font's encoding and glyph names, with the built-in `/Encoding` of an embedded Type 1 program when the font dictionary has none.
3. UCS-2/UTF-16 CMaps.

**Guessed encodings.** Two cases are reported as `pdf_font_encoding_guessed`:
- Bitmap Type 3 fonts from TeX tools name glyphs after their code (`a67`); these are read as TeX text codes.
- Embedded fonts with no encoding information at all.

**Normalized characters.** These replacements are reported in the limitations:
- Ligatures U+FB00 to U+FB06 are expanded to their letters. A ligature is a rendering choice and would otherwise split words for the WordPair test.
- CJK radicals that fonts use for ordinary ideographs are replaced by the equivalent unified ideograph (Unicode property Equivalent_Unified_Ideograph, 328 entries).
- Arabic presentation forms are replaced by their NFKC letters.

**Not decoded:**
- Right-to-left scripts are usually drawn in visual order and are not reordered; their presence is stated as a limitation.
- CJK fonts that rely on Adobe character collections (Japan1, Korea1…) without `/ToUnicode` would need large external tables. Their glyphs are counted as unmapped.

Unmapped glyphs are counted, never replaced by U+FFFD.

**Checked against sources.**
- **Chrome (Skia) PDF:** word sequence and distinct word-pair count identical to the source text.
- **macOS Quartz PDF** (MacRoman TrueType, no `/ToUnicode`): non-whitespace characters identical to the source text. Quartz wraps lines mid-word.
- **Four further Chrome PDFs:** word sequence identical to PDFKit.
- **Sweep, 2026-12-18:** 631 distinct PDFs (by SHA-256) bundled with software installed on the development Mac (licences, manuals, R and Ghostscript documentation). Counts only, no text kept.
  - No crash.
  - Refusals: 103 without a text layer, 2 encrypted, 3 above the text limit.
  - 453 files where PDFKit finds at least 30 words. The share of words in common with PDFKit was ≥ 0.99 for 314 of them and ≥ 0.95 for 394.
  - Medians by producer: Ghostscript 0.997, pdfTeX 0.998, Quartz 0.985.
  - Every file below 0.95 carries a limitation naming the cause (unmapped glyphs, guessed encoding or right-to-left text), except 4. In those 4 the letters are correct and only the layout differs: characters stacked vertically come out one per line.
  - The lowest files are the expected cases: Korean and Japanese CID fonts without mapping, Hebrew and Arabic in visual order, and one file whose own `/ToUnicode` maps letters to dingbats.
  - Where the two disagree on spacing, PDFKit often runs words together ("ofthe"), so 1.0 is not the target.
- **Not tried yet:** Word, Acrobat, InDesign and OCR-layer PDFs.

**Parts.** `body` (all pages; running headers and footers stay in the body), `comments` (annotation contents, authors as personal data), `text_boxes` (form field values).

**Visually hidden text** is reported as structure findings with exact spans: invisible rendering (Tr 3 or 7) or fill alpha below 0.05, white fill, effective size below 1 pt, glyph origin outside the crop or media box. The page is not rendered, so text covered by an image, clipped, or coloured like a non-white background is not detected (stated as a limitation).

**Nothing is executed or opened.** JavaScript is counted, attachments are counted by MIME type, signatures are detected but not verified, links are never followed.

**Hostile input.** Limits:

| Limit | Value |
|---|---|
| File size | 100 MB |
| Decoded size per stream | 60 MB |
| Decoded size in total | 400 MB |
| Stream size for predictor filters (pure Python) | 16 MB |
| Objects | 500,000 |
| Nesting depth | 100 |
| Pages | 20,000 |
| Form nesting | 12 |
| Content operators | 8 million (about 11 s of interpretation at worst) |
| Extracted text | 2,000,000 characters |

Extraction stops at the text limit, because the analysis refuses more than 2,000,000 bytes anyway.

Other safeguards:
- Cycles in the page tree, the `/Prev` chain and form XObjects are cut.
- `/Encrypt` is checked as soon as any trailer or cross-reference stream is read, before any object, so an encrypted file is always refused as encrypted.
- A damaged cross-reference triggers a full-file object scan. Any other parsing error becomes `doc.malformed`.

**Reports.** By default, reports include only the technical metadata values: PDF version, page count, Producer, Creator and dates. Author, Title, XMP identifiers, annotation authors and contents, and form values appear only when excerpts are requested.
