# Text Evidence Inspector — catalogue of AI provenance evidence

**83 entries in eight families · 14 December 2026**

Use this catalogue when designing detectors or reviewing a passage for generation, translation, rewriting, proofreading or other AI assistance. It includes deliberate marks, editable declarations, external records and ordinary features that are sometimes mistaken for AI evidence. Several entries can describe one artefact. Counting them as independent votes exaggerates the evidence.

For a pasted passage, assess wording, code points and visible statements. For an original file, retain its bytes and examine the container before extracting text. To attribute an edit, seek the earlier version plus a record linking the tool to the changed passage. Strength depends on authenticity, scope and alternative explanations. An unavailable detector or stripped metadata leaves the relevant question open.

## Provenance and recorded actions

Original asset, associated credential, or authenticated record. Inspect the claim and determine exactly which object it covers.

| ID | Marker or artefact | Inspection | Interpretation and alternative explanations |
|---|---|---|---|
| 1 | Signed AI creation assertion | Verify asset binding, signature, signer trust and creation action. | Supports a signer-attributed creation claim for the covered asset. |
| 2 | Signed AI editing assertion | Read the edit action, declared AI involvement and any covered region. | Supports the reported edit. Attribute individual sentences only if identified. |
| 3 | Ingredient or component provenance | Trace which embedded image, attachment or source asset a credential covers. | AI artwork in a report says nothing by itself about the prose. |
| 4 | Detached manifest or sidecar receipt | Check whether the external record binds to the original file or version. | A matching filename alone is insufficient. |
| 5 | Signed output hash or provider-issued receipt | Compare the exact bytes under the issuer’s documented hashing rules. | Supports identity with a recorded output. Quotation and later reuse remain possible. |
| 6 | Provider verification response | Record method, text submitted, result, scope, timestamp and service identity. | Supports the service’s qualified finding for the submitted passage. |
| 7 | Ordinary document signature or timestamp | Verify the signer, signed revision and signed content. | Authenticates an endorsement or version; AI involvement requires an explicit claim. |

Background sources for this family include [C2PA implementation guidance](https://spec.c2pa.org/specifications/specifications/2.4/guidance/Guidance.html), [Anthropic’s description of its text watermark](https://www.anthropic.com/news/claude-text-watermark), [Microsoft Purview AI interaction audit records](https://learn.microsoft.com/en-us/purview/audit-copilot).

## Deliberate watermarks in wording

Plain text may retain these signals. A working detector needs the scheme and its prerequisites. Entries describe research families, some overlapping; they do not imply deployment by every provider.

| ID | Marker or artefact | Inspection | Interpretation and alternative explanations |
|---|---|---|---|
| 8 | Keyed token or green-list bias | Score how often eligible tokens fall in the pseudorandom favoured (“green”) subset for their preceding context. Use the specified key, tokenizer and null distribution. The complementary subset is sometimes called the red list. | Evidence for a matching scheme; record sample size and calibration. |
| 9 | Sampling-sequence or distortion-free watermark | Compare observed token choices with the scheme’s keyed sampling sequence. | Ordinary token frequencies may look entirely typical. |
| 10 | Multi-layer or tournament watermark | Use a matching implementation, tokenizer and generation configuration, e.g. local SynthID Text. | SynthID Text uses tournament sampling. Determine usable length and power for the actual detector, model, text and error threshold. Fifty or one hundred tokens is no universal cutoff. |
| 11 | Multi-bit encoded message | Decode the payload and test decoding reliability under the documented method. | Report recovered bits separately from any claim about their issuer. |
| 12 | Lexical substitution watermark | Test a prescribed mapping among contextually interchangeable words. | A synonym preference by itself has little meaning. |
| 13 | Syntactic or semantic watermark | Apply a published decoder for selected grammatical or meaning structures. | A match can reflect post-processing of originally human prose. |
| 14 | Passage-level or mixed-source watermark | Use a detector validated for localization and account for overlapping windows and repeated testing. | An isolated positive window does not attribute the entire document. |
| 15 | Private organizational canary or phrase code | Compare with a pre-existing, documented registry and assess accidental matches. | Can identify a particular distribution workflow; copied phrases inherit the marker. |

Background sources for this family include [Survey of text watermarking designs](https://aclanthology.org/2025.findings-naacl.343/), [Multi-bit watermark research](https://aclanthology.org/2024.naacl-long.224/), [Semantic watermark research](https://aclanthology.org/2026.acl-long.1681/), [Google DeepMind SynthID Text](https://github.com/google-deepmind/synthid-text), [Anthropic’s description of its text watermark](https://www.anthropic.com/news/claude-text-watermark).

## Invisible and visual properties of plain text

Inspect original code points before normalization. Store offsets in the original passage and show a readable context view.

| ID | Marker or artefact | Inspection | Interpretation and alternative explanations |
|---|---|---|---|
| 16 | Zero-width space (U+200B) | Inspect position and repetition. | Can mark valid word or line boundaries. |
| 17 | Zero-width joiner and non-joiner (U+200D/U+200C) | Recognize valid emoji sequences and script-specific joining. | Required or useful in ordinary multilingual text. |
| 18 | Word joiner and U+FEFF | Distinguish an initial encoding signature from an interior occurrence. | May reflect line-breaking control or concatenated files. |
| 19 | Nonbreaking and narrow nonbreaking spaces (U+00A0/U+202F) | Compare ordinary SPACE (U+0020) with NBSP, narrow NBSP, EN SPACE (U+2002) and EM SPACE (U+2003). Record whether placement changes within comparable prose. | Common in French typography; useful negative control. |
| 20 | Soft hyphens and discretionary breaks (U+00AD) | Compare with line wrapping or PDF extraction. | Often introduced by typesetting. |
| 21 | Bidirectional marks, isolates and overrides | Show logical and displayed order with labels. | Arabic, Hebrew and mixed-script text legitimately use direction controls. |
| 22 | Variation selectors | Check whether each selector participates in a recognized variation sequence. | Emoji presentation and ideographic variants are ordinary uses. |
| 23 | Unicode tag characters | Inspect sequences, including recognized emoji flag sequences. | An unexpected run warrants inspection; an issuer remains unknown. |
| 24 | Combining marks and normalization differences | Compare raw characters and normalized views, including composed/decomposed é. | Keyboard, OS and text conversion can differ. |
| 25 | Homoglyphs and mixed scripts | Compare visually similar characters, e.g. Latin a (U+0061) and Cyrillic а (U+0430), or Greek and Latin lookalikes. | May reflect named entities, transcription, spoofing or deliberate encoding. |
| 26 | Private-use, replacement and other control characters | Inventory rare code points, U+FFFD and nonprinting controls with offsets. | Custom fonts, transcoding errors and file conversions are common origins. |
| 27 | Patterned whitespace or line endings | Inspect tabs, repeated spaces, trailing spaces, blank lines, LF/CRLF and periodicity. | Templates, indentation and editors create patterns. |
| 28 | Documented typographic or steganographic payload | Run a specific decoder on anomalous character, case or punctuation sequences. | Successful decoding establishes a payload; attribution requires independent linkage. |
| 29 | Position-based pattern or acrostic | Test a predeclared rule over initials, words or lines. | Chance, poetry and human puzzles readily produce matches. |

Background sources for this family include [Unicode FAQ on default-ignorable characters](https://unicode.org/faq/unsup_char.html), [Unicode Technical Standard 39](https://www.unicode.org/reports/tr39/).

## Visible statements and workflow residue

Plain text can preserve these clues. Capture the literal passage with its speaker, quotation boundaries and context.

| ID | Marker or artefact | Inspection | Interpretation and alternative explanations |
|---|---|---|---|
| 30 | Explicit creation disclosure | Look for a scoped statement such as “Draft generated with …”. | Author declaration; may be quoted, copied, fabricated or included as an example. |
| 31 | Operation-specific disclosure | Distinguish translated, proofread, summarized, expanded, reformulated and drafted. | A proofreading disclosure supports a narrower claim than generation. |
| 32 | Assistant self-reference or refusal | Locate “as a language model”, refusals, capability statements and follow-up offers. | Common in transcripts, classroom examples and articles about AI. |
| 33 | Prompt, role labels or chat delimiters | Identify prompt echo, user/assistant turns and serialized conversation wrappers. | Supports a transcript-like source without authenticating it. |
| 34 | Tool-call or citation-renderer residue | Look for unresolved placeholders, citation IDs, tool names or broken rendering tokens. | May identify an export or rendering workflow; literal examples can be copied. |
| 35 | Share links, conversation IDs or API response identifiers | Check whether the reference resolves to a trusted record and which passage it covers. | A URL or identifier can be pasted into unrelated writing. |
| 36 | Generated scaffold or template residue | Locate bracketed instructions, unfilled fields, fences, literal Markdown such as `**bold**`, `### Heading` or `\_`, and LaTeX delimiters such as `$x$`. Check whether the passage deliberately contains source markup. | Templates and unfinished human drafts also contain them. |

Background sources for this family include [Anthropic’s description of its text watermark](https://www.anthropic.com/news/claude-text-watermark), [W3C Clipboard API](https://www.w3.org/TR/clipboard-apis/).

## Document, layout and clipboard artefacts

Require the original file, markup, rich clipboard representation, or a retained export. A plain-text paste generally loses these layers.

| ID | Marker or artefact | Inspection | Interpretation and alternative explanations |
|---|---|---|---|
| 37 | DOCX tracked insertions and deletions | Map revision spans, author fields and timestamps to the reading view. | Direct evidence of a recorded edit; author labels are editable. |
| 38 | DOCX comments and replies | Map a statement about AI use to its anchored passage. | Records what a reviewer said and where; inspect scope and speaker. |
| 39 | DOCX hidden text, fields and content controls | Inspect hidden runs, field data, placeholders and control tags. | Templates and mail merge also create them. |
| 40 | DOCX custom XML and document properties | Read generator-specific properties and internal application labels. | May identify an exporter or integration; unsigned properties are editable. |
| 41 | Headers, footers, footnotes and endnotes | Check peripheral text for disclosures excluded by body-only extraction. | Determine whether a label covers a section, a quote or the entire work. |
| 42 | PDF creator, producer and XMP metadata | Inspect the original PDF and identify the specific field. | A PDF library can identify the converter shared by many applications. |
| 43 | PDF annotations, attachments and optional layers | Inspect hidden or ancillary content for declarations and receipts. | Attached evidence has its own origin and scope. |
| 44 | PDF OCR or invisible text layer | Compare extracted text with the rendered page. | A discrepancy can identify OCR or accessibility text; it cannot identify its author. |
| 45 | HTML comments, metadata and custom attributes | Inspect original source for generator tags, nested `<span>` elements, `data-*` attributes, font-family styles and syntax-highlighting classes such as `hljs`. These can survive a rich-text paste into Word, Google Docs or a CMS. | CMS, extensions and copy-paste can add or alter them. |
| 46 | Hidden or visually suppressed HTML text | Compare visible rendering with hidden elements, CSS and accessible labels. | Hidden prompts, navigation and accessibility copy have different meanings. |
| 47 | Rich clipboard representations | On explicit paste, compare plain text, HTML and any available rich-text representation. | The HTML may preserve a source link or wrapper absent from plain text. |
| 48 | RTF, ODT, EPUB or Markdown metadata | Inspect format-specific properties, package manifests, comments or front matter. | Explicit author disclosures and generic publishing metadata require different labels. |
| 49 | Layout-based marking | Inspect glyph spacing, baseline shifts, font substitutions, colour or line displacement in the original rendering. | May be document fingerprinting, accessibility or typesetting. Plain text loses much of this. |
| 50 | Embedded media credential | Verify a credential on an embedded figure, screenshot or attachment separately. | Evidence about a component must stay with that component. |

Background sources for this family include [Microsoft guide to hidden data and revision marks](https://support.microsoft.com/en-gb/office/collab-files/remove-hidden-data-and-personal-information-by-inspecting-documents-presentations-or-workbooks), [Adobe guide to hidden PDF information](https://helpx.adobe.com/acrobat/desktop/protect-documents/redact-pdfs/redacting-sanitizing.html), [W3C Clipboard API](https://www.w3.org/TR/clipboard-apis/).

## Revision history and external corroboration

Require a prior version, trusted export, authorized logs or comparison corpus. These are external evidence sources, rather than extra bytes hidden in a sentence.

| ID | Marker or artefact | Inspection | Interpretation and alternative explanations |
|---|---|---|---|
| 51 | Two-version passage diff | Align additions, deletions, translations or paragraph replacements. | Establishes what changed between supplied versions; tool identity needs corroboration. |
| 52 | Version history with actor and time | Link a change to the specific version, actor and operation. | A shared account or integration complicates personal attribution. |
| 53 | Authenticated AI interaction audit event | Identify tool, time, referenced files and event type. | Accessing a document to answer a question does not establish that it was edited. |
| 54 | Prompt and response transcript matched to final text | Compare generated output with the submitted passage and check chronology. | A prompt containing the passage may show that the user supplied it to the model. |
| 55 | Editor acceptance or insertion event | Link an accepted AI suggestion to a tracked range or revision ID. | Stronger evidence of modification when the inserted text survives in the final revision. |
| 56 | Source-controlled agent commit or patch | Compare the patch, verified identity or attestation, parent revision and final text. | A bot label, commit author or co-author trailer alone is a declaration. |
| 57 | Exact match to a verified output archive | Compare the whole passage or hash against a dated, attributable record. | Check that the archive predates the document and whether it reproduced earlier human text. |
| 58 | Near-match to an archived output | Use aligned excerpts and disclose match criteria and corpus size. | Common source material or boilerplate can explain similarity. |
| 59 | Paste events, bulk insertions and timing | Establish which portion entered the document and when, if history records it. | A human draft written elsewhere produces the same event. |
| 60 | Conflicting records or loss during conversion | Compare original and exported versions, claims, hashes and retained layers. | Report the conflict or unavailable layer; disappearance alone establishes no motive. |

Background sources for this family include [Microsoft Purview AI interaction audit records](https://learn.microsoft.com/en-us/purview/audit-copilot), [Microsoft guide to hidden data and revision marks](https://support.microsoft.com/en-gb/office/collab-files/remove-hidden-data-and-personal-information-by-inspecting-documents-presentations-or-workbooks), [C2PA implementation guidance](https://spec.c2pa.org/specifications/specifications/2.4/guidance/Guidance.html).

## Statistical and stylistic observations

These are inferred features, not hidden provenance. Keep separate from watermark and credential results. Without task-, language- and genre-specific validation, do not convert them to authorship probabilities.

| ID | Marker or artefact | Inspection | Interpretation and alternative explanations |
|---|---|---|---|
| 61 | Perplexity or token predictability | Measure next-token predictability with a named reference model. Report tokenizer, domain, language and usable length. Lower perplexity means this model found the passage easier to predict. | Formulaic, technical, translated and second-language prose may be predictable. |
| 62 | Variation in sentence length or token surprise | Report sentence-length dispersion and variation in token surprise separately. Identify the metric, sample size and sentence segmentation rules. A uniform sentence rhythm can be measured without a language model. | Genre, house style and copy-editing can drive the same result. |
| 63 | Lexical and syntactic style profiles | Compare function words, vocabulary diversity, punctuation and grammatical patterns. | Short samples and language changes undermine comparison. |
| 64 | Repetition, parallel lists or recurring transitions | Identify exact structures and their positions. | Academic writing, rubrics and templates intentionally repeat structures. |
| 65 | Authorship change points | Compare adjacent sections or verified prior writing in the same genre and language. | Co-authors, quotations, translation or human editing can explain a shift. |
| 66 | Supervised detector or model-fingerprint score | Record model, version, calibration corpus, operating threshold and known errors. | A vendor percentage may be a classifier score rather than a calibrated probability. |
| 67 | Factual errors, fabricated citations or inconsistent references | Verify each claim or source independently. | A content-quality finding warrants correction regardless of authorship. |
| 68 | Polished wording, em dashes, headings and typographic habits | Use as negative-control examples in English and French. | Do not treat punctuation, polish or a single fashionable word as AI attribution. |

Background sources for this family include [Study of false positives for non-native English writers](https://doi.org/10.1016/j.patter.2023.100779), [Survey of text watermarking designs](https://aclanthology.org/2025.findings-naacl.343/).

## Typographic, lexical and structural patterns in editorial review

Entries 69–83 give concrete tests for the broader observations in entries 61–68. Treat a cluster as a reason to inspect a particular passage. Ask whether a single cause, such as a pasted style guide, could account for every feature. Stronger corroboration links the same passage to a separately documented tool action.

| ID | Marker or artefact | Inspection | Interpretation and alternative explanations |
|---|---|---|---|
| 69 | Dash, quote and apostrophe shifts | Record exact positions of em dashes (—), including unspaced clause joins. Compare straight and curly quotation marks and apostrophes within adjacent prose. | Keyboard settings, smart punctuation, dialogue and publisher conventions affect all three. |
| 70 | Bullet and hyphen variants | Inventory •, ◦ and ▪, hyphen-minus (U+002D), hyphen (U+2010) and nonbreaking hyphen (U+2011). Identify changes at paragraph or list boundaries. | A list level, word processor or rich-text paste can explain the change. |
| 71 | Concentration of selected vocabulary | Count the English examples below per 1,000 words, showing raw counts, passage length and a comparison sample matched for language, period and genre. | A corpus-level association gives weak evidence about one passage. The inventory is illustrative and has no provider-specific interpretation. |
| 72 | Repeated transition frames | Highlight repeated openings, paired clauses and conclusion formulas from the examples below. Show their locations and count repetitions within the section. | Teaching material, translated prose and house style can prescribe the same transitions. |
| 73 | Symmetrical hedging and unsolicited caveats | Locate “on one hand / on the other hand” constructions and qualifications that recur even when the question has a straightforward answer. | Risk analysis, governance writing and editorial policy frequently require qualifications. Whether a caveat is relevant calls for human judgment. |
| 74 | Semantic repetition | Present adjacent sentences that express substantially the same proposition. Ask what fact, qualification or implication the second sentence adds. | Teaching, accessibility and deliberate emphasis often involve restatement. |
| 75 | Repeated groups of three | Count three-part adjective strings, examples or list items, such as “fast, reliable, and scalable.” Compare with other list lengths across the document. | The rhetorical rule of three is longstanding. A single triad has negligible attribution value. |
| 76 | Bold lead-in followed by an explanation | Count list items with a bold label, colon and explanatory sentence, for example `* **Scope:** Review the passage.` Check the source markup if available. | A template can account for every occurrence in a list. |
| 77 | Uniform paragraph density | Report the distribution of sentences per prose paragraph, such as repeated three- or four-sentence blocks. Exclude headings, references, tables and list fragments. | Publication limits, assignments and copy-editing shape paragraph lengths. |
| 78 | Generic opening and forward-looking close | Pair a broad introductory claim with a stock final promise such as “By embracing these strategies, organizations can …”. Show both excerpts in context. | Common in executive summaries, marketing material and student essays. |
| 79 | Abrupt register change | Mark where casual speech, fragments or regional idioms give way to polished corporate prose. Compare comparable sections and identify quotations. | Audience changes, multiple authors and human editing can explain a shift. |
| 80 | Local vocabulary spike | Find a concentration of unusually formal or domain-general terms within one passage relative to adjacent passages or an earlier draft. | A change of topic or an inserted quotation alters vocabulary; a text-only scan cannot identify an “Improve writing” command. |
| 81 | Character or formatting boundary | Align a switch in straight quotes, ASCII spaces or dashes with a paragraph boundary, paste event or tracked replacement. Record before/after code points. | Smart punctuation, a new editor or imported source can create several correlated markers at once. |
| 82 | Loss of individual voice across versions | Align drafts and quote where humour, firm opinions, local idioms or specialist slang were softened or removed. Identify any concurrent change of audience or language. | The wording change is observable. Identifying the editing tool requires separate provenance. |
| 83 | Localized expansion, polishing or translation | Align the original with the revised span. Distinguish added claims, stylistic rewrites and translated passages; retain the surrounding unchanged text as context. | An accepted suggestion or authenticated workflow record can connect the change to a tool. A smooth translation alone cannot. |

### English lexical and phrase examples

| Group | Examples for concordance searches |
|---|---|
| Verbs | delve, underscore, foster, harness, leverage, navigate, streamline, elevate, bolster, embark, unleash |
| Adjectives | pivotal, intricate, nuanced, comprehensive, robust, seamless, transformative, ever-evolving, vibrant, crucial |
| Nouns and metaphorical expressions | tapestry, testament to, landscape, realm, synergy, paradigm, beacon, interplay, symphony |
| Openings and qualifications | “In today’s fast-paced digital landscape …”, “It is important to note that …”, “It’s worth noting …” |
| Paired constructions | “Not only X, but also Y”, “Whether you’re a [X] or a [Y] …” |
| Closing transitions | “In summary”, “Ultimately”, “At its core” |

Use inflected forms where appropriate, for example *underscores* and *underscored*. Display the matched wording so a reviewer can see whether *robust* describes a statistical method or is a generic adjective. Research has measured vocabulary shifts across scientific abstracts. Rates can change over time, and this English list has no validated French equivalent. A claim about the effect of reinforcement learning from human feedback would require evidence about the training process. [Lexical overrepresentation study](https://aclanthology.org/2025.coling-main.426/) · [Changes over time in academic writing](https://aclanthology.org/2025.findings-acl.657/)

## Quick inspection checklist

| Inspection layer | What to look for | Practical method and reporting boundary |
|---|---|---|
| Raw bytes and characters | Zero-width characters, unusual spaces, lookalikes, literal Markdown or LaTeX | Preserve the original. Decode with the identified encoding, enumerate code points and offsets, then inspect each match in context. A byte offset can differ from a displayed character position. |
| Punctuation and layout | Em-dash clusters, mixed quotes, bold lead-ins, recurring triads, uniform paragraphs | Compare a visual scan with counts from source text or rich formatting. Identify any shared template or import boundary. |
| Lexicon and syntax | Repeated phrases, vocabulary spikes, hedging, semantic repetition and low variation in sentence length | Use a concordance, sentence statistics and close reading against a language- and genre-matched baseline. Report examples and denominators. |
| Token distribution | Green-list enrichment, other keyed signals, or unusually low perplexity | Run the watermark verifier only with its prerequisites. Use a separate reference-model calculation for perplexity. Record which test ran, sample size, model or scheme, and threshold where applicable. |
| Hybrid text and provenance | A localized rewrite, register change, formatting boundary or loss of voice | Align drafts and inspect tracked changes, accepted suggestions or authenticated records. State separately what changed and what links the edit to a tool. |

## Recording a finding

Capture input type, original-file and analyzed-text hashes where available, source version, offset convention, passage or object location, observation, method and version, operation claimed, issuer and verification status, scope, alternative explanations, and unavailable evidence. Keep “unavailable”, “test inconclusive”, “threshold not reached” and “signal detected” distinct. For keyed tests, include sample size and calibrated statistic without exposing the key. For revision claims, capture the before and after text or authorized hashes and the record linking that change to the tool.

**Example.** A French nonbreaking space is a formatting observation. A tracked replacement establishes a recorded edit. A comment attached to that replacement saying “J’ai utilisé Claude pour reformuler ce paragraphe” is a scoped self-report. An authenticated editor event linking the accepted suggestion to the same replacement provides independent corroboration. Report each observation at its own level.
