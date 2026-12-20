# Text Evidence Inspector — Quick start

Everything runs on your computer. The text is not sent anywhere unless you explicitly choose **Google Docs…**.

## 1. Install
* **macOS (Apple Silicon):** open the `.dmg`, drag **Text Evidence Inspector** to **Applications**. Until the release is notarized, the first launch requires right-click › **Open**.
* **Windows 11 x64:** run the `…-setup.exe` installer (no administrator rights needed), then start the app from the Start menu.

The app starts in your system language (English or French) and remembers your choice. Switch at any time with **English / Français** at the top right.

## 2. Add a passage
* **Paste** — or type directly into the Passage box.
* **Open text…** — `.txt`/`.md` (UTF-8), Word `.docx`, OpenDocument `.odt`, Apple Pages `.pages`, PDF `.pdf` (text layer only: a scan without text is not read, and encrypted PDFs must be unlocked first).
* **Google Drive…** — opens the chooser in your Google Drive folder (install Google Drive for desktop first).
* **Google Docs…** — imports a native Google Docs document from its link after a Google sign-in. One-time setup: [GOOGLE_DOCS_SETUP.md](GOOGLE_DOCS_SETUP.md).
* **Try example** — synthetic samples, including a Word file with comments and tracked changes.

## 3. Analyze
Click **Analyze text** (⌘/Ctrl+Return). Formatting, disclosure phrases (English and French) and document structure always run. To run the research watermark test, enter a key or click **Use public demonstration key**; give the key a label if you want it named in reports (the key itself is never saved or exported).

Changing the passage or a setting marks results **out of date**; analyze again before exporting.

## 4. Read the results
* **Findings** — select a row: the occurrence is highlighted in the passage and the panel explains it, including ordinary explanations.
* **Characters** — invisible and unusual characters by code point.
* **Document** — parts and metadata. Text outside the body (comments, deletions, notes) has a grey background.
* **Coverage** — what ran. *Insufficient input* ≠ *Detection threshold not reached*. Provider checks are not run and have no score.
* **Summary** — overview and interpretation rules.

Remember: authorship cannot be determined from these results; French nonbreaking spaces are ordinary typography; a disclosure may be a quotation or a denial.

## 5. Export and clean
* **Export JSON… / Export HTML…** — choose whether to include excerpts, the file name and people’s names (off by default; even hashes can identify a document).
* **Clean a copy…** — saves a sanitized `.txt` plus `…cleaning-log.json`. The original is never changed; statements about AI use are never removed.

Keyboard: ⌘/Ctrl+O open · ⌘/Ctrl+Return analyze · Esc cancel · ⌘/Ctrl+E JSON · ⌘/Ctrl+Shift+E HTML · ⌘/Ctrl+K clean · ⌘/Ctrl+1…5 tabs · Ctrl+Tab leaves the passage editor · F1 help.
