# Text Evidence Inspector — desktop implementation handoff

**Owner:** Marc-André Léger · **Source baseline:** 0.1.0 · **Target:** first distributable bilingual desktop release · **Companion:** TextEvidenceInspector_Claude_Launch.md

## 1. Product decision

Build an offline desktop application for someone reviewing a passage in French, English, or a mixture of both. The reviewer must be able to open a text, inspect each observation in context, see which watermark tests actually ran, and export a report that another reviewer can interpret. A researcher with the appropriate configuration can additionally run a keyed test. A first-time user must be able to install the application and complete this workflow without Python, a terminal, an account, or an internet connection.

The unit of evidence is a finding about a specified passage and method. A public classroom key can demonstrate detection. An unmarked passage can still be machine-generated. Carry both facts through the interface, sample exercise, and reports. Exclude an aggregate “percentage written by AI,” automated misconduct judgments, and provider identification inferred from typography.

**Proposed delivery boundary.** English and Canadian French, macOS Apple Silicon and Windows 11 x64, a packaged GUI and a compatible CLI, paste and UTF-8 plain-text import, human-readable and machine-readable reports. Treat Intel Mac, Windows ARM64, PDF/DOCX extraction, OCR, cloud verification, batch processing, and stylistic classifiers as follow-on scope. Record the oldest macOS version actually supported by the selected dependencies and verified by a native run. If an existing repository specifies another supported target, reconcile it explicitly before advertising coverage.

## 2. Establish the baseline before changing it

Start with the existing checkout if present. Otherwise extract TextEvidenceInspector.zip into a clean project directory. The supplied archive has one project root, TextEvidence/, containing inspector.py, test_inspector.py, README.md, examples/marked.txt, examples/control.txt and examples/example.key. Run the tests from that root; fixture lookup in the baseline depends on the working directory.

| Existing behavior | Contract or implementation consequence |
|---|---|
| Seven unittest cases pass in 0.1.0 | Preserve these as regression tests. Run a second time from the installed project or package to catch fixture path assumptions. |
| WordPair-HMAC-v1 with the supplied key | Marked fixture gives 238 green pairs of 238 distinct pairs. Control gives 123 of 246. With the wrong key the marked fixture stays below threshold. Both fixtures are synthetic. |
| Research eligibility and threshold | Minimum 40 distinct adjacent pairs, one-sided Hoeffding upper bound at most 0.001. Keep the NFC normalization, case folding, pair deduplication, HMAC encoding, high-bit convention and log-base-10 output. The bound assumes a preselected key independent of the null text. |
| UTF-8 input limited to 2,000,000 bytes | Count encoded bytes, including line endings as analyzed. Reject empty/whitespace-only input, oversize input, and malformed UTF-8 with a localized recovery action. |
| Original code-point offsets | Unicode observations include counts and first eight offsets per code point. Phrase observations include a total and first 20 matches. Preserve caps in legacy output and disclose truncation in the reviewer view. |
| Existing CLI | Preserve positional file input, --key-file, --synthid-bundle, JSON stdout and nonzero errors. Keep the inspector.py compatibility entry point for source users. Capture golden JSON before refactoring. |
| Existing GUI | Tkinter currently shows raw JSON. Editing text or changing a key leaves previous output visible; Save recomputes. Introduce explicit current/stale state and bind exports to one completed analysis. |
| Optional SynthID adapter | Imports heavy dependencies lazily, uses local tokenizer files and CPU, and has no end-to-end validation in the supplied archive. Maintain its experimental status until independently exercised. |

## 3. Application structure and desktop workflow

Prefer an incremental Python implementation. Retain Tk/ttk if the native accessibility and packaging checks pass. Separate the analysis engine, immutable analysis result, locale catalogs, report rendering, and desktop state. Use platform-native file choosers and menu conventions. Make a short decision record if a toolkit change is needed, including packaging, accessibility and maintenance consequences. Keep the core usable on its own without GUI or machine-learning dependencies.

| Reviewer action | Expected behavior |
|---|---|
| First launch | Select a supported system language, fall back to English, and provide an immediately visible English / Français control. Show Paste, Open text and Try example. |
| Open, paste or edit | Show the passage and its source type. Treat .txt as UTF-8. Preserve input used for offsets and hashing. Confirm before discarding unsaved edits. Failed or cancelled file selection preserves the current work. |
| Choose analysis | Run format and disclosure checks by default in both languages. Offer keyed tests separately. Label the public demonstration key. Show requirements for an unavailable adapter. |
| Analyze | Analyze a snapshot of the input and settings. Keep the window responsive at the byte limit. Ignore late worker results after edits or cancellation. A failing optional detector leaves completed observations available with the failure identified. |
| Inspect | Present findings by method. Show count, readable explanation and paired source context. Selecting an observation highlights the exact occurrence. Expose invisible characters by code point and name in a separate view. Preserve the underlying passage. |
| Review coverage | Show tested, skipped and unavailable methods, settings that affect interpretation, and the difference between insufficient evidence and a completed test below threshold. Show production provider checks as untested in this release. |
| Export | Export the last current result as versioned JSON or self-contained UTF-8 HTML in either supported language. Disable export of stale findings and explain how to rerun. Switching interface language may rerender an existing result without rerunning analysis. |
| Clear or close | Clear the passage, findings and key from application state; cancel pending work. Persist only non-sensitive preferences, including locale. |

The default window should support ordinary laptop displays and keyboard-only operation. Include standard Open, Analyze, Export and Close actions, predictable tab order, visible focus, accessible labels for result controls, native copy shortcuts, and status text independent of colour. Check findings navigation and file selection with VoiceOver and Narrator on the respective operating systems.

## 4. Evidence and reporting contract

Represent detector identity, method version, execution status and outcome separately. Use stable codes internally. Localize presentation at the boundary. Proposed execution states are completed, untested, unavailable, insufficient_input, failed and cancelled. A completed keyed test has a signal_detected or threshold_not_reached outcome. Only emit a statistic when it was actually computed. Record research configuration identity using a user-assigned nonsecret label. Exclude keys and reversible representations of keys from reports and logs.

For WordPair, display green pairs, distinct pairs, threshold, minimum pairs, and the log10 tail upper bound with its unit and assumptions. For a validated SynthID run, display its parallel fields with an explicitly named p-value. Keep these statistic types distinct. A threshold selected for one passage and one key does not retain the same interpretation after searching many keys or passages. A positive or negative fixture verifies software behavior. Measuring detection performance on edited documents is a separate empirical study.

Retain the prototype's English machine-readable values and existing structure on the legacy CLI path. Define a new versioned schema for desktop JSON and offer explicit CLI selection for it. Include schema version, application and detector versions, timestamp with time zone, input kind, SHA-256 of analyzed UTF-8 text, byte length, offset convention, findings, coverage, and applicable limitations. If the file contains a BOM or CRLF, document precisely which bytes contribute to the digest and preserve baseline behavior on the legacy path. Use the same result object for both exports. Never silently substitute original-file hash for analyzed-text hash.

HTML export must escape every piece of user-controlled text, including filenames and excerpts. Use no external scripts, fonts or stylesheets. Default to counts, positions and method details; offer explicit opt-in for source excerpts. Document that even short excerpts and hashes can be identifying. The legacy JSON includes matched phrases; preserve compatibility and explain that difference in the CLI guide. Use atomic local writes, confirm overwrite and report permission failures without losing results.

## 5. Bilingual implementation and editorial review

Use separate en and fr-CA resource catalogs and stable message IDs. Localize menus, titles, tooltips, buttons, keyboard help, progress and error messages, detector explanations, report headings, first-run examples, installer copy under project control, and user guides. OS-owned dialogs may follow the system locale. The language switch must preserve the open document, selection, result and unsaved state, and persist after restart. Render plural forms, number separators, dates and French punctuation appropriately. Keep numeric JSON values, hashes, method identifiers, and offsets locale-independent.

| Concept | English | Français (Canada) |
|---|---|---|
| Run analysis | Analyze text | Analyser le texte |
| Formatting observation | Nonbreaking space | Espace insécable |
| Research test outcome | Signal detected for this key | Signal détecté pour cette clé |
| Completed test below threshold | Detection threshold not reached | Seuil de détection non atteint |
| Insufficient input | Too few distinct word pairs | Nombre insuffisant de paires de mots distinctes |
| Coverage | This test was not run | Ce test n’a pas été exécuté |
| Interpretation | Authorship cannot be determined from this result. | Ce résultat ne permet pas de déterminer qui a rédigé le texte. |

Keep disclosure rules separate from interface language. A French interface must find an English disclosure inside a French paragraph and vice versa. Include multilingual fixtures with accented and decomposed characters, quotation or denial, emoji, bidi controls, narrow nonbreaking spaces and repeated phrases. Report the matched wording with context. Preserve original code-point offsets across normalized matching and translate them to the GUI toolkit's indexing convention before highlighting. Treat quotes and negation as context for the reviewer.

## 6. Optional detector and privacy boundaries

Expose local SynthID through an explicit research settings panel or documented optional companion. A missing dependency, missing tokenizer, incompatible config, short input, invalid statistic, and completed negative test require distinct behavior. Verify current upstream documentation before selecting an exact dependency set. Pin and record the versions actually tested. Use trusted configuration data, offline tokenization, disabled remote code, and bounded resource use. If the dependency set is impractical to ship, retain the CLI adapter with bilingual setup instructions and show its availability accurately in the GUI.

Verify a known marked completion, an unmarked completion, and a mismatched configuration using the matching generator and tokenizer before advertising a working research integration. Record generator settings, fixture provenance and round-trip tokenization outcome. Keep providers such as OpenAI, Anthropic and Google distinct from locally tested research schemes. Never infer production coverage from a public reference implementation.

The base application operates fully offline. Avoid telemetry, automatic model downloads, background update calls, persistent document histories and plaintext secrets in preferences or crash logs. Do not promise secure erasure from system memory. Third-party dependencies and generated fixtures must have recorded provenance and redistribution terms before inclusion.

Upstream references for implementation verification: [Google DeepMind SynthID Text](https://github.com/google-deepmind/synthid-text), [OpenAI textGrain](https://github.com/openai/textgrain), [OpenAI provenance scope](https://openai.com/index/eu-text-provenance/), [Anthropic watermark information](https://www.anthropic.com/news/claude-text-watermark).

## 7. Build, package and release

Produce reproducible build instructions and locked dependencies appropriate to each native target. A practical starting point is PyInstaller with its required Tk resources, a macOS .app in a DMG, and a Windows x64 per-user installer containing the executable. Use the repository's existing packaging conventions when suitable. Build on a native runner for each OS and architecture. Bundle both languages and demo files as read-only resources. Resolve resources relative to the installed package, never the launching user's current directory. The installed base application must work without developer tools.

| Target | Native verification and artifact |
|---|---|
| macOS Apple Silicon | Launch from Finder after copying the app to Applications; verify architecture, menus, French accents, offline analysis and export. Support Developer ID signing, hardened runtime, notarization and stapling for a public build. Record Gatekeeper assessment of the distributed artifact. |
| Windows 11 x64 | Install as a standard user, launch from Start, test an accented path with spaces, export, upgrade and uninstall. Support Authenticode signing and timestamping for distributed binaries and installer. Verify signature on the final artifact. |

Keep signing credentials in the owner's approved keychain or CI secret store. Record native command output, artifact names, architecture, build identifiers and SHA-256 checksums in a release manifest. When credentials are absent, produce explicitly unsigned internal artifacts where feasible and report which signing steps remain. Missing access to one OS leaves that target unverified. Distinguish built, smoke-tested, signed, and ready for public distribution. Do not publish, submit for notarization using an unapproved account, or create a release in an external repository without owner authorization.

## 8. Implementation sequence and acceptance

1. **Baseline.** Locate the source, run all seven tests, capture fixture counts, CLI JSON and failure behavior. Record the proposed platform targets and package layout. Continue directly into implementation.
2. **Core and state.** Extract the engine, status model, catalogs and report schema. Add snapshot identity, cancellation, stale-result handling and deterministic comparison tests. Retain the source CLI entry point.
3. **Desktop and localization.** Implement the entire open-to-export workflow, bilingual help and example exercise. Exercise mixed-language input and switch languages mid-review. Validate HTML and JSON exports from the same result.
4. **Packaging.** Build native artifacts, include fixtures and catalogs, document signing and generate checksums. Test the installed application offline under a fresh user profile.
5. **Release review.** Write English and French quick-start guides, CLI examples, limitations, supported systems and release notes. Deliver code, native build definitions, builds actually produced, checksums and a dated acceptance record.

| Acceptance check | Pass condition |
|---|---|
| Regressions and compatibility | All seven original tests pass. Both fixture counts, the wrong-key case, no-key behavior and legacy CLI output remain compatible. |
| Boundaries and import | Exactly 2,000,000 bytes accepted for valid nonblank UTF-8; one byte over rejected. Exercise malformed UTF-8, BOM, CRLF, non-ASCII paths, empty input, read failures and cancelled open. |
| UI correctness | Edit or change the key during analysis; obsolete results never replace current findings. Save failure preserves results. Select a match following emoji or combining marks and verify the exact original selection. |
| Language parity | Both catalogs have matching IDs and placeholders. Both languages support the full workflow and report export. Switching locale changes presentation while preserving numeric results, source offsets and input hash. |
| Evidence integrity | Quoted “generated by ChatGPT” is shown in context. A French punctuation sample produces a formatting observation. Untested providers have no score. Duplicate pairs do not inflate sample size. |
| Safe export and local operation | HTML renders script-like text literally. No key appears in exported data, logs or preferences. Base analysis, examples and export work with networking disabled. |
| Native delivery | Record four installed-app smoke runs: macOS/EN, macOS/fr-CA, Windows/EN, Windows/fr-CA. Each covers launch, input, findings navigation, locale, example and export. Record installer, upgrade/uninstall, signing and accessibility checks separately. |
| Research adapter | Record real fixture results and pinned environment, or identify the adapter as experimental with its exact unverified dependency or platform. Optional failure does not invalidate base findings. |

Use a final acceptance ledger with columns for requirement, OS/architecture, locale, build, result (pass/fail/blocked), evidence path and remaining action. Reserve “passed” for an executed check. Leave the owner a precise command or manual procedure for any check that needs their native machine or signing access.
