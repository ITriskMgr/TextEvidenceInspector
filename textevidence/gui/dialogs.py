"""Secondary windows: cleaning, research settings, Google Docs import, help."""
from __future__ import annotations

import json
import os
import threading
import webbrowser
from dataclasses import fields, replace
from typing import TYPE_CHECKING, Optional

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .. import engine, inputs
from ..clean import CleanOptions, clean_source
from ..export import atomic_write_text
from ..resources import read_resource_text

if TYPE_CHECKING:  # pragma: no cover
    from .app import App

CLEAN_OPTION_ORDER = ("invisible", "tags", "bidi", "bidi_marks", "soft_hyphens", "controls",
                      "variation_selectors", "private_use", "homoglyphs", "spaces", "french_spaces",
                      "nfc", "line_endings", "body_only")


def _modal(app: "App", title: str) -> tk.Toplevel:
    win = tk.Toplevel(app.root)
    win.title(title)
    win.transient(app.root)
    win.bind("<Escape>", lambda e: win.destroy())
    return win


class CleanerDialog:
    """Preview and save a sanitized copy. The passage itself is never modified."""

    def __init__(self, app: "App", source: inputs.SourceText):
        self.app = app
        self.source = source
        t = app.t
        self.win = win = _modal(app, t("clean.title"))
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=t("clean.intro"), wraplength=560, justify="left").pack(anchor="w")
        scope = ttk.Label(frame, text=t("clean.scope"), wraplength=560, justify="left", style="Muted.TLabel")
        scope.pack(anchor="w", pady=(6, 8))
        box = ttk.LabelFrame(frame, text=t("clean.options"), padding=8)
        box.pack(fill="x")
        defaults = CleanOptions()
        self.vars = {}
        for name in CLEAN_OPTION_ORDER:
            if name == "body_only" and source.document is None:
                continue
            var = tk.BooleanVar(value=getattr(defaults, name))
            var.trace_add("write", lambda *a: self.preview())
            ttk.Checkbutton(box, text=t(f"clean.opt.{name}"), variable=var).pack(anchor="w")
            self.vars[name] = var
        self.summary = ttk.Label(frame, wraplength=560, justify="left")
        self.summary.pack(anchor="w", pady=8)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text=t("clean.save"), command=self.save).pack(side="left")
        ttk.Button(buttons, text=t("clean.load"), command=self.load).pack(side="left", padx=6)
        ttk.Button(buttons, text=t("btn.close"), command=win.destroy).pack(side="right")
        self.result = None
        self.preview()
        win.grab_set()

    def options(self) -> CleanOptions:
        values = {name: var.get() for name, var in self.vars.items()}
        if "body_only" not in values:
            values["body_only"] = False
        return CleanOptions(**values)

    def preview(self) -> None:
        t = self.app.t
        self.result = clean_source(self.source, self.options())
        if not self.result.total and not self.result.removed_parts:
            self.summary.configure(text=t("clean.nothing"))
            return
        lines = [t("clean.total", count=self.result.total)]
        for action, count in sorted(self.result.counts.items()):
            lines.append("• " + t("clean.action", label=t(f"clean.act.{action}"), count=t.number(count)))
        if self.result.removed_parts:
            lines.append("• " + t("clean.parts_removed", parts=", ".join(
                t(f"part.{p}") for p in self.result.removed_parts)))
        self.summary.configure(text="\n".join(lines))

    def save(self, path: Optional[str] = None) -> Optional[str]:
        t = self.app.t
        if self.result is None:
            return None
        if path is None:
            path = filedialog.asksaveasfilename(parent=self.win, defaultextension=".txt",
                                                initialfile=t("clean.default_name") + ".txt",
                                                filetypes=[(t("filetypes.text"), "*.txt")])
            if not path:
                return None
        try:
            atomic_write_text(path, self.result.text)
            atomic_write_text(path + ".cleaning-log.json",
                              json.dumps(self.result.log(), indent=2, ensure_ascii=False) + "\n")
        except OSError as exc:
            messagebox.showerror(t("error.title"), t("export.failed", reason=exc.strerror or type(exc).__name__),
                                 parent=self.win)
            return None
        messagebox.showinfo(t("clean.title"), t("clean.saved", name=os.path.basename(path)), parent=self.win)
        return path

    def load(self) -> None:
        if self.result is not None:
            self.win.destroy()
            self.app.load_cleaned(self.source, self.result)


class ResearchDialog:
    def __init__(self, app: "App"):
        from ..documents import gdocs
        self.app = app
        t = app.t
        self.win = win = _modal(app, t("research.title"))
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=t("research.intro"), wraplength=520, justify="left").pack(anchor="w")
        box = ttk.LabelFrame(frame, text=t("options.synthid"), padding=8)
        box.pack(fill="x", pady=8)
        missing = engine.synthid_missing_modules()
        if missing:
            ttk.Label(box, text=t("research.synthid.missing", modules=", ".join(missing)),
                      wraplength=500, justify="left").pack(anchor="w")
        ttk.Checkbutton(box, text=t("research.synthid.enable"), variable=app.synthid_enabled,
                        command=self._changed).pack(anchor="w")
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text=t("research.synthid.bundle")).pack(anchor="w")
        self.bundle_label = ttk.Label(row, text=app.synthid_bundle or t("research.synthid.none"),
                                      style="Muted.TLabel")
        self.bundle_label.pack(side="left")
        ttk.Button(row, text=t("btn.choose"), command=self.choose_bundle).pack(side="right")

        gbox = ttk.LabelFrame(frame, text=t("gdocs.settings"), padding=8)
        gbox.pack(fill="x")
        self.gstatus = ttk.Label(gbox, wraplength=500, justify="left")
        self.gstatus.pack(anchor="w")
        grow = ttk.Frame(gbox)
        grow.pack(fill="x", pady=(4, 0))
        ttk.Button(grow, text=t("gdocs.import_client"), command=self.import_client).pack(side="left")
        ttk.Button(grow, text=t("gdocs.forget"), command=gdocs.forget_token).pack(side="left", padx=6)
        self._gstatus()
        ttk.Button(frame, text=t("btn.close"), command=win.destroy).pack(side="right", pady=(8, 0))

    def _gstatus(self) -> None:
        from ..documents import gdocs
        t = self.app.t
        self.gstatus.configure(text=t("gdocs.configured") if gdocs.is_configured() else t("gdocs.not_configured"))

    def _changed(self) -> None:
        self.app._settings_changed()
        self.app._refresh_options()

    def choose_bundle(self) -> None:
        path = filedialog.askdirectory(parent=self.win)
        if path:
            self.app.synthid_bundle = path
            self.bundle_label.configure(text=path)
            self._changed()

    def import_client(self) -> None:
        from ..documents import DocumentError, gdocs
        path = filedialog.askopenfilename(parent=self.win, filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            gdocs.import_client_file(path)
        except (DocumentError, OSError, ValueError):
            messagebox.showerror(self.app.t("error.title"), self.app.t("gdoc.bad_client"), parent=self.win)
        self._gstatus()


def gdoc_import(app: "App", reference: Optional[str] = None) -> None:
    from ..documents import DocumentError, gdocs
    t = app.t
    if not gdocs.is_configured():
        if messagebox.askyesno(t("gdocs.title"), t("gdocs.setup_needed"), parent=app.root):
            ResearchDialog(app)
        return
    if reference is None:
        reference = simpledialog.askstring(t("gdocs.title"), t("gdocs.prompt"), parent=app.root)
        if not reference:
            return
    try:
        ref = gdocs.parse_reference(reference)
    except DocumentError as exc:
        app.error(exc)
        return
    if not messagebox.askokcancel(t("gdocs.title"), t("gdocs.confirm"), parent=app.root):
        return
    if not app._confirm_replace():
        return
    cancel = threading.Event()
    app.status_extra = t("gdocs.waiting")
    app._refresh_state()
    outcome = {}

    def work():
        try:
            outcome["doc"] = gdocs.import_document(ref, webbrowser.open, cancel.is_set)
        except Exception as exc:  # reported to the user
            outcome["error"] = exc

    thread = threading.Thread(target=work, name="tei-gdocs", daemon=True)
    thread.start()

    def poll():
        if thread.is_alive():
            app.root.after(200, poll)
            return
        app.status_extra = ""
        if "error" in outcome:
            app.error(outcome["error"])
            app._refresh_state()
            return
        try:
            app.load_source(inputs.from_google_doc(outcome["doc"]))
        except inputs.InputError as exc:
            app.error(exc)

    app.root.after(200, poll)


def _text_window(app: "App", title: str, body: str) -> tk.Toplevel:
    win = _modal(app, title)
    win.geometry("720x620")
    text = tk.Text(win, wrap="word", padx=14, pady=12, font=("TkTextFont", 13), relief="flat")
    sb = ttk.Scrollbar(win, command=text.yview)
    text.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    text.pack(fill="both", expand=True)
    text.insert("1.0", body)
    text.configure(state="disabled")
    text.focus_set()
    return win


def show_help(app: "App") -> None:
    name = "fr-CA" if app.t.locale == "fr-CA" else "en"
    _text_window(app, app.t("menu.help.guide"), read_resource_text(f"data/help/{name}.txt"))


def show_shortcuts(app: "App") -> None:
    from .app import MOD_LABEL
    t = app.t
    rows = [
        (f"{MOD_LABEL}O", t("shortcuts.open")), (f"{MOD_LABEL}Shift+O", t("shortcuts.drive")),
        (f"{MOD_LABEL}Return", t("shortcuts.analyze")), ("Esc", t("shortcuts.cancel")),
        (f"{MOD_LABEL}E", t("shortcuts.export_json")), (f"{MOD_LABEL}Shift+E", t("shortcuts.export_html")),
        (f"{MOD_LABEL}K", t("shortcuts.clean")), (f"{MOD_LABEL}1 … 5", t("shortcuts.tabs")),
        (f"{MOD_LABEL}C", t("shortcuts.copy")), ("Tab / Shift+Tab", t("shortcuts.move")),
        ("Ctrl+Tab", t("shortcuts.leave_text")), (f"{MOD_LABEL}W", t("shortcuts.close")), ("F1", t("shortcuts.help")),
    ]
    _text_window(app, t("shortcuts.title"), "\n".join(f"{k:<22} {v}" for k, v in rows))
