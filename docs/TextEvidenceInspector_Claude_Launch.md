# Claude Code launch prompt

Place this file and TextEvidenceInspector_Claude_Handoff.md beside the existing TextEvidence project or the supplied TextEvidenceInspector.zip. Open Claude Code in that directory and paste the block below.

```text
Implement the bilingual desktop release of Text Evidence Inspector described in TextEvidenceInspector_Claude_Handoff.md. Read the handoff and any applicable repository instructions first. You are responsible for implementation, tests, native packaging and an evidence-based delivery report. Continue past planning into working software.

Locate the existing inspector.py, test_inspector.py, README.md and examples/. If the original ZIP is the only source, inspect its contents and extract into a fresh project directory. Preserve existing user changes. If neither source form exists, identify the missing input before attempting to recreate it. From the project root run python3 -m unittest -v (use the platform's Python launcher on Windows). Record the baseline and both example results.

Implement the handoff in dependency order. Retain the existing Python engine and CLI contracts wherever possible. Deliver an English and Canadian French desktop workflow covering paste/open, local analysis, contextual highlights, method coverage, and JSON and HTML export. Integrate language switching, input/result freshness, keyboard navigation and offline help. Preserve the distinction between formatting observations, disclosure phrases, research-key signals, and untested providers. Keep optional heavy dependencies outside the base installation. If a toolkit or dependency must change, document the reason and continue.

Build and test on the available native platforms. Create native package recipes and a repeatable verification path for macOS Apple Silicon and Windows x64. Exercise installed builds in both languages, offline, with the supplied controls and the handoff's edge cases. Keep an acceptance ledger tied to actual commands, artifacts and manual checks. Do not substitute mocks for a real SynthID integration test or an OS build for an installed-app smoke test.

Use existing authorized local tooling and CI where available. If another OS, a signing identity or a compatible research environment is unavailable, finish all independent work. Label the specific release step blocked, produce feasible internal builds, and leave the exact procedure for completing it. Keep credentials, input texts and research keys out of logs. Do not publish externally.

Finish by reporting what was implemented, how to launch the app and run tests on each OS, which checks actually passed, the paths and checksums of packages produced, and remaining platform or research limitations. Include bilingual user documentation and the completed acceptance ledger in the repository.
```
