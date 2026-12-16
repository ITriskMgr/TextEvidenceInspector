# Text Evidence Inspector — agent rules

Read docs/HANDOFF_OPENCODE.md first (state, architecture, commands, open work),
then docs/DECISIONS.md and the spec docs/TextEvidenceInspector_Claude_Handoff.md.

- Public Apache-2.0 repo: never commit keys, input texts, real reports, OAuth clients or tokens.
- Never push, tag, publish, sign or notarize without explicit owner approval.
- Python >= 3.9 stdlib only at runtime. Use .venv/bin/python (Tk 8.6) for the GUI; system python3 has no Tk.
- Before finishing any change, from the repo root: .venv/bin/python -m unittest; python3 tools/check_catalogs.py.
- Keep the legacy CLI byte-identical to tests/golden/. Don't edit textevidence/legacy.py.
- Every user-facing string goes in both textevidence/locales/en.json and textevidence/locales/fr-CA.json.
- No literal invisible/combining characters in .py files (use \uXXXX). No network code outside documents/gdocs.py.
- The cleaner never removes disclosure statements or defeats watermarks (DECISIONS D3).
- Never output an "AI %", an authorship verdict or a provider score.
- Record verified checks in docs/ACCEPTANCE.md; "pass" only for checks actually run.
