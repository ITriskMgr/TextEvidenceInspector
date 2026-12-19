# Command-line guide / Guide de la ligne de commande

From source: `python3 inspector.py …` or `python3 -m textevidence …`.
Packaged: `tei` (macOS: `"/Applications/Text Evidence Inspector.app/Contents/MacOS/tei"`; Windows: `%LOCALAPPDATA%\Programs\Text Evidence Inspector\tei.exe`).

## Compatibility with 0.1.0 / Compatibilité avec 0.1.0

For UTF-8 text files without any of the new options, output is **byte-identical to 0.1.0** (verified by `tests/test_legacy_cli.py` against `tests/golden/`):

```bash
inspector.py examples/marked.txt --key-file examples/example.key     # legacy JSON on stdout
inspector.py document.txt > report.json
inspector.py completion.txt --synthid-bundle ./bundle                 # experimental, see README
```

Errors print `Inspection failed: …` on stderr with exit status 2. The legacy JSON keeps the field `"version": "0.1.0"` (it identifies the legacy report format), English values and up to 20 **matched phrases** — that is, short excerpts of the text. The new report format below contains **no excerpts by default**.

*Pour les fichiers texte UTF-8 sans nouvelle option, la sortie est identique octet pour octet à celle de 0.1.0. Le JSON hérité contient jusqu’à 20 phrases trouvées (des extraits du texte); le nouveau format n’en contient aucun par défaut.*

## Desktop report format / Format de rapport de bureau

Selected by `--format json|html`, by any new option, or automatically for `.docx`, `.odt`, `.pages` and `.pdf` inputs.

| Option | Effect / Effet |
|---|---|
| `--format json` | Versioned JSON (`schema: text-evidence-inspector.report`, `schema_version: 1.0`) |
| `--format html` | Self-contained HTML (no scripts, fonts or external stylesheets) |
| `--lang en\|fr-CA` | Language of HTML and messages (default: system) / langue du HTML et des messages |
| `--include-excerpts` | Adds excerpts, the file name, metadata values and people’s names / ajoute extraits, nom de fichier, valeurs de métadonnées et noms |
| `--key-file K` / `--demo-key` | Runs WordPair-HMAC-v1 with a key file or the public demonstration key |
| `--key-label L` | Non-secret label recorded for the key / étiquette non secrète |
| `--run-synthid` | With `--synthid-bundle`, runs the experimental SynthID adapter in the new format |
| `-o FILE` / `--force` | Atomic write; refuses to overwrite without `--force` |
| `--clean OUT.txt` | Writes a cleaned copy and `OUT.txt.cleaning-log.json`; input unchanged |
| `--gdoc URL_OR_ID` | Imports a Google Docs document (network, sign-in; see GOOGLE_DOCS_SETUP.md) |
| `--version` | Prints the version |

Examples / Exemples :

```bash
tei rapport.docx --format html --lang fr-CA -o rapport.html
tei essay.txt --demo-key --format json -o essay.json
tei "Mon disque/essai.odt" --include-excerpts --format json      # Google Drive for desktop path
tei essay.txt --clean essay-clean.txt                             # + essay-clean.txt.cleaning-log.json
tei --gdoc "https://docs.google.com/document/d/…/edit" --format html -o gdoc.html
```

## JSON fields / Champs JSON

* `input.analyzed_text_sha256` — SHA-256 of the UTF-8 encoding of the analyzed text, **including** a leading byte order mark (U+FEFF) and the original CR/LF bytes. For an unedited UTF-8 text file it equals `input.original_file_sha256`. For documents it differs: the analyzed text is extracted from the file. The two are never substituted for each other.
* Offsets: zero-based **Unicode code point** offsets into the analyzed text; end exclusive. Document parts give the span of each part.
* `methods[]`: `id`, `version`, `kind`, `status` (`completed`, `untested`, `unavailable`, `insufficient_input`, `failed`, `cancelled`), `outcome` (`signal_detected`, `threshold_not_reached`; keyed tests only), `statistics` (only values actually computed), `parameters`, `reason`.
* WordPair statistics: `distinct_pairs`, `green_pairs`, `log10_tail_upper_bound` (`statistic_type: one_sided_hoeffding_upper_bound`); SynthID: `p_value` (`frequentist_p_value`). These are different statistic types.
* `findings[]`: `code`, `count`, `occurrences[{start,end,flags}]`, `occurrences_truncated`, `catalogue_refs` (entries of the marker catalogue), `details`.
* Keys are never written. Excerpts and personal data only with `--include-excerpts`.

Exit status: 0 success, 2 failure (message on stderr, localized for the new format).
