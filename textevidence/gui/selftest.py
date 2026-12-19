"""Automated desktop smoke test, runnable from source or from the installed app.

    TextEvidenceInspector --self-test OUTPUT_DIR [--lang fr-CA]

It drives the real window (no mocks of the engine or Tk): examples, analysis,
findings navigation and exact highlighting after emoji and combining marks,
stale-result handling, an edit during analysis, a language switch that keeps
the result, JSON/HTML export from one result, document structure and the
cleaner. Modal message boxes are answered automatically and recorded. Results
are written to OUTPUT_DIR/selftest-result.json. This complements, and does not
replace, the manual installed-app checks in docs/ACCEPTANCE.md.
"""
from __future__ import annotations

import json
import os
import platform
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import List, Optional


def run_self_test(out_dir: str, lang: Optional[str] = None) -> int:
    import tkinter as tk
    from tkinter import messagebox

    from .. import APP_VERSION, resources
    from ..model import M_WORDPAIR, SIGNAL_DETECTED
    from .app import App

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    checks: List[dict] = []
    dialogs: List[str] = []
    for name in ("showinfo", "showwarning", "showerror"):
        setattr(messagebox, name, lambda title=None, message=None, n=name, **kw: dialogs.append(n))
    messagebox.askyesno = lambda *a, **k: True
    messagebox.askokcancel = lambda *a, **k: True
    messagebox.askyesnocancel = lambda *a, **k: False

    root = tk.Tk()
    app = App(root, lang, persist_prefs=False)
    start_locale = app.t.locale

    def check(name, ok, detail=""):
        checks.append({"check": name, "passed": bool(ok), "detail": str(detail)})

    def pump(seconds=0.2):
        end = time.time() + seconds
        while time.time() < end:
            root.update()
            time.sleep(0.01)

    def analyze_and_wait(timeout=30.0):
        app.analyze()
        end = time.time() + timeout
        while app.session.running and time.time() < end:
            root.update()
            time.sleep(0.01)
        pump(0.15)

    try:
        pump(0.3)
        check("window_title", root.title() == app.t("app.title"), root.title())

        app.load_example("marked")
        app.use_demo_key()
        analyze_and_wait()
        wp = app.session.result.method(M_WORDPAIR) if app.session.result else None
        check("marked_example_signal", wp is not None and wp.outcome == SIGNAL_DETECTED,
              wp.statistics if wp else None)
        check("export_enabled_when_current", "disabled" not in app.buttons["export_json"].state())

        app.load_example("control")
        app.use_demo_key()
        analyze_and_wait()
        wp = app.session.result.method(M_WORDPAIR)
        check("control_example_below_threshold", wp.outcome == "threshold_not_reached", wp.statistics)

        app.key_var.set("")
        app.load_example("mixed")
        analyze_and_wait()
        result = app.session.result
        check("mixed_analyzed", result is not None and len(result.findings) >= 8,
              len(result.findings) if result else None)
        # exact highlighting for every stored occurrence, including after emoji / combining marks
        bad = []
        for f in result.findings:
            for o in f.occurrences:
                a, b = app.highlight(o.start, o.end)
                if app.text.get(a, b) != result.text[o.start:o.end]:
                    bad.append((f.code, o.start))
        check("highlight_exact_all_occurrences", not bad, bad[:5])
        emoji_after = [o for f in result.findings for o in f.occurrences if o.start > result.text.find("\U0001F468")]
        check("highlight_after_emoji_tested", bool(emoji_after), len(emoji_after))
        # navigate findings tree with selection events
        items = [i for i in app.item_targets if not i.startswith("c")]
        app.tree.selection_set(items[0])
        app.tree.focus(items[0])
        pump(0.1)
        check("finding_selection_highlights", bool(app.text.tag_ranges("hit")))
        detail = app.detail.get("1.0", "end")
        check("detail_panel_filled", len(detail.strip()) > 20, detail[:60])
        analysis_id = result.analysis_id

        # language switch keeps result and offsets
        other = "fr-CA" if start_locale == "en" else "en"
        app.set_locale(other)
        pump(0.1)
        check("locale_switched", app.t.locale == other and app.notebook.tab(0, "text") == app.t("tab.findings"),
              app.notebook.tab(0, "text"))
        check("result_preserved_after_switch", app.session.result is not None and
              app.session.result.analysis_id == analysis_id and app.session.is_current)

        json_path = app.export("json", str(out / f"report-{other}.json"), include_excerpts=False)
        html_path = app.export("html", str(out / f"report-{other}.html"), include_excerpts=True)
        data = json.loads(Path(json_path).read_text(encoding="utf-8")) if json_path else {}
        check("json_export", data.get("analysis_id") == analysis_id and data.get("excerpts_included") is False)
        html_text = Path(html_path).read_text(encoding="utf-8") if html_path else ""
        check("html_export_same_result", analysis_id in html_text and f'lang="{other}"' in html_text)
        check("html_has_no_script", "<script" not in html_text.lower())
        check("no_key_in_exports", resources.demo_key() not in html_text and
              resources.demo_key() not in json.dumps(data))
        app.set_locale(start_locale)

        # stale results: edit the passage
        app.text.insert("end", " x")
        pump(0.1)
        check("edit_marks_stale", app.session.is_stale)
        before = len(dialogs)
        check("stale_export_refused", app.export("json", str(out / "stale.json"), False) is None and
              len(dialogs) > before and not (out / "stale.json").exists())
        check("stale_highlight_disabled", app.highlight(0, 1) is None)

        # edit during analysis: the late result must be discarded
        app.analyze()
        app.text.insert("end", " y")
        end = time.time() + 30
        while app.session.running and time.time() < end:
            root.update()
            time.sleep(0.01)
        pump(0.2)
        check("edit_during_analysis_discarded", not app.session.is_current)

        # documents
        app.load_example("docx")
        analyze_and_wait()
        r = app.session.result
        codes = {f.code for f in r.findings}
        check("docx_structure", {"doc.comment", "doc.tracked_insertion", "doc.tracked_deletion",
                                 "doc.hidden_text"} <= codes, sorted(codes))
        comment = next(f for f in r.findings if f.code == "disclosure.operation")
        a, b = app.highlight(comment.occurrences[0].start, comment.occurrences[0].end)
        check("docx_comment_disclosure_highlight", app.text.get(a, b).startswith("J"),
              comment.occurrences[0].flags)

        # cleaner
        from .dialogs import CleanerDialog
        app.load_example("mixed")
        dialog = CleanerDialog(app, app.session.snapshot(app.text.get("1.0", "end-1c")))
        pump(0.1)
        saved = dialog.save(str(out / "cleaned.txt"))
        log = json.loads((out / "cleaned.txt.cleaning-log.json").read_text(encoding="utf-8")) if saved else {}
        check("cleaner_saves_copy_and_log", saved is not None and log.get("counts", {}).get("invisible") == 1
              and "\u200b" not in (out / "cleaned.txt").read_text(encoding="utf-8"), log.get("counts"))
        check("cleaner_keeps_disclosures", "généré par ChatGPT" in (out / "cleaned.txt").read_text(encoding="utf-8"))
        check("original_passage_unchanged", "\u200b" in app.text.get("1.0", "end-1c"))
        dialog.win.destroy()
    except Exception:
        check("unexpected_exception", False, traceback.format_exc())
    finally:
        try:
            app.session.dirty = False
            app.close()
        except Exception:
            pass

    passed = all(c["passed"] for c in checks)
    record = {
        "self_test": "text-evidence-inspector-desktop-smoke",
        "passed": passed,
        "version": APP_VERSION,
        "frozen": bool(getattr(sys, "frozen", False)),
        "executable": os.path.basename(sys.executable),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "tk": tk.TkVersion,
        "start_locale": start_locale,
        "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "dialogs_answered": dialogs,
        "checks": checks,
    }
    (out / "selftest-result.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                                             encoding="utf-8")
    if sys.stdout is not None:  # windowed Windows executables have no console
        print(("PASS" if passed else "FAIL") + f" {sum(c['passed'] for c in checks)}/{len(checks)} -> "
              f"{out / 'selftest-result.json'}")
    return 0 if passed else 1
