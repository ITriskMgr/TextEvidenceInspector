# Text Evidence Inspector 0.1.0

A local research prototype for inspecting UTF-8 plain text. Python 3.9+ is sufficient for the base command-line tool. The desktop interface also needs Tk (check with `python3 -m tkinter`). After extracting the archive, open Terminal in this folder.

    python3 inspector.py

Paste text or open a file, then choose Analyze. Leave the key blank for a general inspection. Save current report exports JSON. With a research key, the desktop runs the bundled word-pair test. Input limit is two million UTF-8 bytes. Extract text from PDF or Word separately and retain the original if provenance matters. Extraction can change spaces and ligatures.

## Reproduce the demonstration

    python3 inspector.py examples/marked.txt --key-file examples/example.key
    python3 inspector.py examples/control.txt --key-file examples/example.key
    python3 inspector.py document.txt > report.json
    python3 -m unittest -v

The two fixtures are synthetic word sequences. Both were generated programmatically. Only the first was generated with the research watermark. This illustrates why an unremarkable result cannot establish human authorship. The public example key is for demonstrations. In the desktop app use the file's contents as the key.

## Reading the evidence

The format inventory counts Unicode format controls (category Cf) and nonbreaking spaces U+00A0/U+202F, with up to eight zero-based Unicode code-point offsets per character. These characters occur in ordinary typography, emoji and multilingual writing. French punctuation routinely uses nonbreaking spaces. Phrase matching records up to 20 literal English or French matches and their positions. Check the surrounding passage for quotation, denial or an actual disclosure. Absence of a phrase has no diagnostic meaning. Reports contain matched phrases, offsets and a SHA-256 digest of the analyzed UTF-8 text. GUI paste and file extraction can alter that digest.

The research scheme normalizes to NFC, case-folds, extracts runs of Unicode alphanumerics, and classifies each distinct adjacent word pair with HMAC-SHA256. The UTF-8 pair is separated by a null byte and the high bit of the digest determines its class. Only distinct pairs count. Assuming a preselected key independent of the null text and independent fair hash classes, the one-sided Hoeffding upper bound is exp(-2 max(0, hits - n/2)^2/n). We report its base-10 logarithm. A signal requires at least 40 distinct pairs and a bound at or below 0.001. These are prototype design choices. The bound concerns a single prespecified test. Searching keys or passage boundaries invalidates that interpretation. A match with a publicly known key can be deliberately constructed.

## Optional Google SynthID Text research mode (command line)

Use a separate Python environment compatible with the upstream synthid-text package. Install the upstream notebook extras (`python -m pip install 'synthid-text[notebook]'`). Use a trusted local generation configuration and the exact tokenizer used to generate the output. Place the tokenizer's save_pretrained directory at bundle/tokenizer and the generator's SynthID constructor parameters in bundle/watermark.json. Required parameters for the referenced single-key configuration include ngram_len, key, depth, context_history_size and skip_first_ngram_calls. The adapter selects CPU. Keep the key file private. Exclude the prompt from the passage.

    python inspector.py completion.txt --synthid-bundle ./bundle

This adapter uses the upstream frequentist detector. The single-test threshold is 0.001. Retokenizing decoded text may change token IDs. Validate the token round trip and run known positive and negative completions from your generator before interpreting results. The adapter is experimental and has not been run end to end against a matching SynthID generator here. It does not cover speculative dual-key generation. The base app makes no calls to commercial verification services.

## Scope of conclusions

Short, quoted, translated, edited or mixed-source passages can make a watermark hard to interpret. A positive result pertains to the tested scheme, key and passage. The tool cannot identify who used AI, how much of a passage was edited, or which person wrote it. With student or employee work, a passage-level result alone cannot establish misconduct. No authorship probability or empirically validated accuracy rate is available.

## Provider documentation checked December 14, 2026

- OpenAI production scope and detector access: https://openai.com/index/eu-text-provenance/
- OpenAI research implementation: https://github.com/openai/textgrain
- Anthropic detector access: https://www.anthropic.com/news/claude-text-watermark
- DeepMind single-key reference and upstream installation instructions: https://github.com/google-deepmind/synthid-text

## License

Apache License 2.0. See [LICENSE](LICENSE).
