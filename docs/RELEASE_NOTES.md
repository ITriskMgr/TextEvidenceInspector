# Release notes

## 0.2.0 (in preparation)
* Bilingual desktop application (English, Canadian French) with language switching that keeps results.
* Direct analysis of Word (.docx), OpenDocument (.odt) and Apple Pages (.pages) files: document parts, tracked changes, comments, hidden text, metadata and version history.
* PDF text layer (.pdf): page text, annotations and form fields as parts; invisible, transparent, white, sub-1-pt and off-page text reported with exact spans; attachments, JavaScript, signatures, layers and incremental updates counted (never opened or run); document information and XMP metadata. No OCR; encrypted PDFs are refused.
* HTML reports no longer state “Plain-text input does not preserve document metadata…” for Word, OpenDocument, Pages and PDF inputs (the JSON report already omitted it).
* Google Drive through Google Drive for desktop; Google Docs import on explicit request (only network feature).
* Findings by method with exact highlighting; Characters, Document, Coverage and Summary views.
* Versioned JSON and self-contained HTML reports, excerpts and personal data only on request.
* “Clean a copy”: sanitized copy with change log; disclosure statements are never removed.
* 0.1.0 command line preserved byte for byte; new `--format`, `--lang`, `--clean`, `--gdoc` options.
* macOS Apple Silicon DMG (unsigned internal build); Windows x64 installer recipe and CI.
