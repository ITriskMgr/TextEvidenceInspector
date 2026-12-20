"""Tk/ttk desktop application (English and Canadian French)."""
from __future__ import annotations

import json
import os
import queue
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .. import APP_NAME, APP_VERSION, engine, gdrive, inputs, prefs, report, resources
from ..clean import CleanOptions, clean_source
from ..export import atomic_write_text
from ..i18n import LANGUAGE_NAMES, LOCALES, Translator, normalize_locale
from ..inputs import MAX_BYTES, InputError
from ..model import (COMPLETED, FAILED, M_STRUCTURE, M_WORDPAIR, UNTESTED, AnalysisResult, Cancelled, Finding)
from ..present import (detail_value_lines, details_text, finding_explanation, finding_title,
                       flag_text, method_name, outcome_text, part_name, status_text, visible)
from ..syslocale import system_locale
from .state import Session
from .textindex import OffsetMapper

IS_MAC = sys.platform == "darwin"
MOD = "Command" if IS_MAC else "Control"
MOD_LABEL = "⌘" if IS_MAC else "Ctrl+"
MAX_TREE_OCCURRENCES = 200
TEXT_SUFFIXES = ("*.txt", "*.text", "*.md", "*.csv", "*.log")
DOC_SUFFIXES = ("*.docx", "*.docm", "*.dotx", "*.odt", "*.ott", "*.pages", "*.pdf", "*.gdoc")
EXAMPLES = (("marked", "marked.txt"), ("control", "control.txt"), ("mixed", "mixed.txt"),
            ("docx", "structure_sample.docx"))


def initial_locale(explicit: Optional[str]) -> str:
    if explicit in LOCALES:
        return explicit
    return prefs.load_locale() or normalize_locale(system_locale())


class App:
    def __init__(self, root: tk.Tk, locale: Optional[str] = None, persist_prefs: bool = True):
        self.root = root
        self.persist_prefs = persist_prefs
        self.t = Translator(initial_locale(locale))
        self.session = Session()
        self.results: "queue.Queue[Tuple[int, object]]" = queue.Queue()
        self.cancel_event: Optional[threading.Event] = None
        self.mapper: Optional[OffsetMapper] = None
        self.item_targets: Dict[str, Tuple[int, int, Optional[Finding]]] = {}
        self.item_findings: Dict[str, Finding] = {}
        self.texts: List[Tuple[object, str, str]] = []   # (widget, option, message id)
        self.synthid_enabled = tk.BooleanVar(value=False)
        self.synthid_bundle: Optional[str] = None
        self.demo_key_active = False
        self._loading = False
        self.last_dir: Optional[str] = None
        self.status_extra = ""
        self._build()
        self.refresh_language()
        self._refresh_state()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(80, self._poll)

    # ================================================================ construction
    def _label(self, widget, key: str, option: str = "text"):
        self.texts.append((widget, option, key))
        return widget

    def _build(self) -> None:
        root = self.root
        root.title(APP_NAME)
        root.geometry("1220x800")
        root.minsize(900, 600)
        style = ttk.Style(root)
        style.configure("Title.TLabel", font=("TkDefaultFont", 18, "bold"))
        style.configure("Muted.TLabel", foreground="#5b5b60")
        style.configure("State.TLabel", font=("TkDefaultFont", 12, "bold"))
        style.configure("Treeview", rowheight=24)
        style.configure("Accent.TButton", font=("TkDefaultFont", 13, "bold"))
        style.configure("Panel.TLabel", font=("TkDefaultFont", 12, "bold"))

        outer = ttk.Frame(root, padding=(12, 10, 12, 6))
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer)
        header.pack(fill="x")
        titles = ttk.Frame(header)
        titles.pack(side="left", fill="x", expand=True)
        self._label(ttk.Label(titles, style="Title.TLabel"), "app.title").pack(anchor="w")
        self._label(ttk.Label(titles, style="Muted.TLabel"), "app.subtitle").pack(anchor="w")
        lang = ttk.Frame(header)
        lang.pack(side="right")
        self._label(ttk.Label(lang), "label.language").pack(side="left", padx=(0, 6))
        self.lang_var = tk.StringVar(value=LANGUAGE_NAMES[self.t.locale])
        self.lang_box = ttk.Combobox(lang, textvariable=self.lang_var, state="readonly", width=10,
                                     values=[LANGUAGE_NAMES[x] for x in LOCALES])
        self.lang_box.pack(side="left")
        self.lang_box.bind("<<ComboboxSelected>>", lambda e: self.set_locale(
            next(k for k, v in LANGUAGE_NAMES.items() if v == self.lang_var.get())))

        panel = ttk.Frame(outer, padding=(0, 8, 0, 0))
        panel.pack(fill="x")
        self._label(ttk.Label(panel, style="Muted.TLabel"), "panel.steps").pack(side="left")
        self.panel_key = ttk.Label(panel, style="Muted.TLabel")
        self.panel_key.pack(side="right")
        self.panel_status = ttk.Label(panel, style="Panel.TLabel")
        self.panel_status.pack(side="right", padx=(0, 12))

        bars = ttk.Frame(outer, padding=(0, 8, 0, 6))
        bars.pack(fill="x")
        bar = ttk.Frame(bars)
        bar.pack(fill="x")
        bar2 = ttk.Frame(bars)
        bar2.pack(fill="x", pady=(4, 0))
        self.buttons: Dict[str, ttk.Button] = {}

        def button(parent, key, cmd, side="left"):
            b = self._label(ttk.Button(parent, command=cmd), f"btn.{key}")
            b.pack(side=side, padx=2)
            self.buttons[key] = b
            return b

        button(bar, "paste", self.paste_clipboard)
        button(bar, "open", self.open_file)
        button(bar, "drive", self.open_drive)
        button(bar, "gdocs", self.import_gdoc)
        self.example_button = self._label(ttk.Menubutton(bar), "btn.example")
        self.example_menu = tk.Menu(self.example_button, tearoff=False)
        self.example_button["menu"] = self.example_menu
        self.example_button.pack(side="left", padx=2)
        button(bar, "clear", self.clear, side="right")
        button(bar2, "analyze", self.analyze).configure(style="Accent.TButton")
        button(bar2, "cancel", self.cancel)
        ttk.Separator(bar2, orient="vertical").pack(side="left", fill="y", padx=8)
        button(bar2, "export_json", lambda: self.export("json"))
        button(bar2, "export_html", lambda: self.export("html"))
        ttk.Separator(bar2, orient="vertical").pack(side="left", fill="y", padx=8)
        button(bar2, "clean", self.open_cleaner)

        panes = ttk.PanedWindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True)

        left = ttk.Frame(panes)
        panes.add(left, weight=1)
        passage = self._label(ttk.LabelFrame(left, padding=6), "label.passage")
        passage.pack(fill="both", expand=True)
        self.source_label = ttk.Label(passage, style="Muted.TLabel")
        self.source_label.pack(anchor="w")
        text_frame = ttk.Frame(passage)
        text_frame.pack(fill="both", expand=True, pady=4)
        self.text = tk.Text(text_frame, wrap="word", undo=True, font=("TkTextFont", 13), height=12, width=50,
                            highlightthickness=2, padx=6, pady=6)
        scroll = ttk.Scrollbar(text_frame, command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("hit", background="#ffd84d", foreground="#000000")
        self.text.tag_configure("otherpart", background="#eef0f4")
        self.text.tag_raise("hit")
        self.text.bind("<<Modified>>", self._on_modified)
        self.parts_label = ttk.Label(passage, style="Muted.TLabel", wraplength=520, justify="left")
        self.parts_label.pack(anchor="w", fill="x")
        self.size_label = ttk.Label(passage, style="Muted.TLabel")
        self.size_label.pack(anchor="w")

        options = self._label(ttk.LabelFrame(left, padding=6), "options.title")
        options.pack(fill="x", pady=(6, 0))
        self.always_label = self._label(ttk.Label(options, wraplength=520, justify="left"), "options.always")
        self.always_label.pack(anchor="w", fill="x")
        keyrow = ttk.Frame(options)
        keyrow.pack(fill="x", pady=(6, 0))
        self._label(ttk.Label(keyrow), "options.key").grid(row=0, column=0, columnspan=3, sticky="w")
        self.key_var = tk.StringVar()
        self.key_entry = ttk.Entry(keyrow, textvariable=self.key_var, show="•", width=28)
        self.key_entry.grid(row=1, column=0, sticky="we", padx=(0, 6))
        self.show_key = tk.BooleanVar(value=False)
        self._label(ttk.Checkbutton(keyrow, variable=self.show_key, command=self._toggle_key),
                    "options.show_key").grid(row=1, column=1, sticky="w")
        self._label(ttk.Button(keyrow, command=self.use_demo_key), "options.demo").grid(row=1, column=2, padx=6)
        self._label(ttk.Label(keyrow), "options.key_label").grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.key_label_var = tk.StringVar()
        ttk.Entry(keyrow, textvariable=self.key_label_var, width=28).grid(row=3, column=0, sticky="we", padx=(0, 6))
        keyrow.columnconfigure(0, weight=1, minsize=240)
        self.key_note = ttk.Label(options, style="Muted.TLabel", wraplength=520, justify="left")
        self.key_note.pack(anchor="w", fill="x", pady=(4, 0))
        sid = ttk.Frame(options)
        sid.pack(fill="x", pady=(6, 0))
        self._label(ttk.Label(sid), "options.synthid").pack(side="left")
        self._label(ttk.Button(sid, command=self.open_research), "menu.analysis.research").pack(side="right")
        self.synthid_label = ttk.Label(options, style="Muted.TLabel", wraplength=520, justify="left")
        self.synthid_label.pack(anchor="w", fill="x")
        self.key_var.trace_add("write", lambda *a: self._key_changed())
        self.key_label_var.trace_add("write", lambda *a: self._settings_changed())

        right = ttk.Frame(panes)
        panes.add(right, weight=1)
        self.notebook = ttk.Notebook(right)
        self.notebook.pack(fill="both", expand=True)
        self.tabs: Dict[str, ttk.Frame] = {}
        for key in ("findings", "characters", "document", "coverage", "summary"):
            frame = ttk.Frame(self.notebook, padding=6)
            self.notebook.add(frame, text=key)
            self.tabs[key] = frame
        self._build_findings(self.tabs["findings"])
        self.char_tree = self._tree(self.tabs["characters"], ("code_point", "name", "category", "count", "first_offsets"),
                                    (90, 260, 80, 70, 200))
        self.char_note = ttk.Label(self.tabs["characters"], style="Muted.TLabel", wraplength=560)
        self.char_note.pack(anchor="w", fill="x", pady=(4, 0))
        self.char_tree.bind("<<TreeviewSelect>>", self._char_selected)
        self.doc_tree = self._tree(self.tabs["document"], ("source", "name", "value"), (180, 200, 260))
        self.doc_note = ttk.Label(self.tabs["document"], style="Muted.TLabel", wraplength=560, justify="left")
        self.doc_note.pack(anchor="w", fill="x", pady=(4, 0))
        self.cov_tree = self._tree(self.tabs["coverage"], ("method", "status", "outcome", "details"),
                                   (230, 110, 170, 330))
        self.cov_note = ttk.Label(self.tabs["coverage"], style="Muted.TLabel", wraplength=560, justify="left")
        self.cov_note.pack(anchor="w", fill="x", pady=(6, 0))
        self.summary = tk.Text(self.tabs["summary"], wrap="word", height=10, relief="flat", padx=8, pady=8,
                               font=("TkTextFont", 13))
        self.summary.pack(fill="both", expand=True)
        self.summary.configure(state="disabled")

        status = ttk.Frame(outer, padding=(0, 6, 0, 0))
        status.pack(fill="x")
        self.state_label = ttk.Label(status, style="State.TLabel", wraplength=1000, justify="left")
        self.state_label.pack(side="left", fill="x", expand=True)
        self.progress = ttk.Progressbar(status, mode="indeterminate", length=160)

        for label in (self.parts_label, self.always_label, self.key_note, self.synthid_label):
            label.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(200, e.width - 4)))
        for label in (self.char_note, self.doc_note, self.cov_note):
            label.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(200, e.width - 4)))
        self._build_menus()
        self._bind_shortcuts()

    def _tree(self, parent, columns, widths) -> ttk.Treeview:
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
        for col, width in zip(columns, widths):
            tree.column(col, width=width, anchor="w", stretch=True)
        sb = ttk.Scrollbar(frame, command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        tree.columns_keys = columns  # type: ignore[attr-defined]
        return tree

    def _build_findings(self, frame) -> None:
        panes = ttk.PanedWindow(frame, orient="vertical")
        panes.pack(fill="both", expand=True)
        top = ttk.Frame(panes)
        panes.add(top, weight=3)
        self.tree = ttk.Treeview(top, columns=("count", "position"), selectmode="browse")
        self.tree.column("#0", width=380, stretch=True)
        self.tree.column("count", width=70, anchor="e", stretch=False)
        self.tree.column("position", width=110, anchor="w", stretch=False)
        sb = ttk.Scrollbar(top, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._finding_selected)
        bottom = ttk.Frame(panes)
        panes.add(bottom, weight=2)
        self.detail = tk.Text(bottom, wrap="word", height=9, relief="flat", padx=8, pady=6,
                              font=("TkTextFont", 12))
        self.detail.tag_configure("h", font=("TkTextFont", 12, "bold"))
        self.detail.tag_configure("mono", font=("TkFixedFont", 12))
        self.detail.tag_configure("match", background="#ffd84d", foreground="#000000")
        self.detail.pack(fill="both", expand=True)
        self.detail.configure(state="disabled")

    def _build_menus(self) -> None:
        self.menubar = tk.Menu(self.root)
        self.root.configure(menu=self.menubar)

    def _rebuild_menus(self) -> None:
        t = self.t
        m = self.menubar
        m.delete(0, "end")
        acc = lambda key: f"{MOD_LABEL}{key}"  # noqa: E731
        file = tk.Menu(m, tearoff=False)
        file.add_command(label=t("menu.file.open"), accelerator=acc("O"), command=self.open_file)
        file.add_command(label=t("menu.file.open_drive"), accelerator=acc("⇧O" if IS_MAC else "Shift+O"),
                         command=self.open_drive)
        file.add_command(label=t("menu.file.import_gdoc"), command=self.import_gdoc)
        file.add_command(label=t("menu.file.paste"), command=self.paste_clipboard)
        examples = tk.Menu(file, tearoff=False)
        for key, _ in EXAMPLES:
            examples.add_command(label=t(f"example.{key}"), command=lambda k=key: self.load_example(k))
        file.add_cascade(label=t("menu.file.example"), menu=examples)
        file.add_separator()
        file.add_command(label=t("menu.file.export_json"), accelerator=acc("E"), command=lambda: self.export("json"))
        file.add_command(label=t("menu.file.export_html"), accelerator=acc("⇧E" if IS_MAC else "Shift+E"),
                         command=lambda: self.export("html"))
        file.add_command(label=t("menu.file.clean"), accelerator=acc("K"), command=self.open_cleaner)
        file.add_separator()
        file.add_command(label=t("menu.file.clear"), command=self.clear)
        file.add_command(label=t("menu.file.close"), accelerator=acc("W"), command=self.close)
        m.add_cascade(label=t("menu.file"), menu=file)

        edit = tk.Menu(m, tearoff=False)
        edit.add_command(label=t("menu.edit.cut"), accelerator=acc("X"),
                         command=lambda: self.root.focus_get() and self.root.focus_get().event_generate("<<Cut>>"))
        edit.add_command(label=t("menu.edit.copy"), accelerator=acc("C"), command=self.copy)
        edit.add_command(label=t("menu.edit.paste"), accelerator=acc("V"),
                         command=lambda: self.root.focus_get() and self.root.focus_get().event_generate("<<Paste>>"))
        edit.add_command(label=t("menu.edit.select_all"), accelerator=acc("A"),
                         command=lambda: self.text.tag_add("sel", "1.0", "end-1c"))
        m.add_cascade(label=t("menu.edit"), menu=edit)

        analysis = tk.Menu(m, tearoff=False)
        analysis.add_command(label=t("menu.analysis.run"), accelerator=acc("↩" if IS_MAC else "Enter"),
                             command=self.analyze)
        analysis.add_command(label=t("menu.analysis.cancel"), accelerator="Esc", command=self.cancel)
        analysis.add_separator()
        analysis.add_command(label=t("menu.analysis.research"), command=self.open_research)
        m.add_cascade(label=t("menu.analysis"), menu=analysis)

        view = tk.Menu(m, tearoff=False)
        for i, key in enumerate(("findings", "characters", "document", "coverage", "summary"), 1):
            view.add_command(label=t(f"menu.view.{key}"), accelerator=acc(str(i)),
                             command=lambda n=i - 1: self.notebook.select(n))
        m.add_cascade(label=t("menu.view"), menu=view)

        language = tk.Menu(m, tearoff=False)
        self.lang_menu_var = tk.StringVar(value=self.t.locale)
        for loc in LOCALES:
            language.add_radiobutton(label=LANGUAGE_NAMES[loc], value=loc, variable=self.lang_menu_var,
                                     command=lambda l=loc: self.set_locale(l))
        m.add_cascade(label=t("menu.language"), menu=language)

        helpm = tk.Menu(m, tearoff=False)
        helpm.add_command(label=t("menu.help.guide"), accelerator="F1", command=self.show_help)
        helpm.add_command(label=t("menu.help.shortcuts"), command=self.show_shortcuts)
        helpm.add_command(label=t("menu.help.about"), command=self.show_about)
        m.add_cascade(label=t("menu.help"), menu=helpm)

        self.example_menu.delete(0, "end")
        for key, _ in EXAMPLES:
            self.example_menu.add_command(label=t(f"example.{key}"), command=lambda k=key: self.load_example(k))

    def _bind_shortcuts(self) -> None:
        r = self.root
        tag = "TEIShortcuts"
        bindings = {
            f"<{MOD}-o>": self.open_file, f"<{MOD}-O>": self.open_drive,
            f"<{MOD}-Return>": self.analyze, f"<{MOD}-e>": lambda: self.export("json"),
            f"<{MOD}-E>": lambda: self.export("html"), f"<{MOD}-w>": self.close,
            f"<{MOD}-k>": self.open_cleaner, "<F1>": self.show_help,
        }
        for i in range(1, 6):
            bindings[f"<{MOD}-Key-{i}>"] = lambda n=i - 1: self.notebook.select(n)
        for seq, fn in bindings.items():
            r.bind_class(tag, seq, lambda e, f=fn: (f(), "break")[1])
        r.bind_class(tag, "<Escape>", lambda e: (self.cancel() if self.session.running else None))
        self.tree.bind(f"<{MOD}-c>", lambda e: (self.copy(), "break")[1])

        def add_tag(widget):
            tags = widget.bindtags()
            if tag not in tags:
                widget.bindtags((tag,) + tags)
            for child in widget.winfo_children():
                add_tag(child)
        add_tag(r)

    # ================================================================ language
    def set_locale(self, locale: str) -> None:
        if locale not in LOCALES or locale == self.t.locale:
            return
        self.t = Translator(locale)
        if self.persist_prefs:
            prefs.save_locale(locale)
        self.refresh_language()

    def refresh_language(self) -> None:
        t = self.t
        self.root.title(t("app.title"))
        for widget, option, key in self.texts:
            try:
                widget.configure(**{option: t(key)})
            except tk.TclError:
                pass
        for i, key in enumerate(("findings", "characters", "document", "coverage", "summary")):
            self.notebook.tab(i, text=t(f"tab.{key}"))
        self.lang_var.set(LANGUAGE_NAMES[t.locale])
        if hasattr(self, "lang_menu_var"):
            self.lang_menu_var.set(t.locale)
        self.tree.heading("#0", text=t("col.observation"))
        self.tree.heading("count", text=t("col.count"))
        self.tree.heading("position", text=t("col.position"))
        for tree in (self.char_tree, self.doc_tree, self.cov_tree):
            for col in tree.columns_keys:  # type: ignore[attr-defined]
                tree.heading(col, text=t(f"col.{col}"))
        self.char_note.configure(text=t("chars.note"))
        self.cov_note.configure(text=t("coverage.note") + " " + t("coverage.assumption"))
        self._rebuild_menus()
        self._render_results()
        self._refresh_source_label()
        self._refresh_options()
        self._refresh_state()

    # ================================================================ passage
    def _set_text(self, text: str) -> None:
        self._loading = True
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.edit_reset()
        self.text.edit_modified(False)
        self._loading = False
        self.mapper = None

    def _confirm_replace(self) -> bool:
        if self.session.dirty and self.text.get("1.0", "end-1c").strip():
            return messagebox.askyesno(self.t("confirm.discard.title"), self.t("confirm.discard"),
                                       parent=self.root)
        return True

    def load_source(self, source: inputs.SourceText) -> None:
        self.cancel()
        self.session.load(source)
        self._set_text(source.text)
        self._mark_parts()
        self._render_results()
        self._refresh_source_label()
        self._refresh_state()

    def _mark_parts(self) -> None:
        self.text.tag_remove("otherpart", "1.0", "end")
        src = self.session.origin
        if src is None or src.document is None:
            return
        mapper = OffsetMapper(src.text)
        for p in src.document.parts:
            if p.name != "body":
                self.text.tag_add("otherpart", mapper.index(p.start), mapper.index(p.end))

    def open_path(self, path: str) -> bool:
        from ..gdrive import is_google_shortcut
        if is_google_shortcut(path):
            return self._gdoc_from_shortcut(path)
        try:
            source = inputs.load_file(path)
        except InputError as exc:
            self.error(exc)
            return False
        self.last_dir = os.path.dirname(path)
        self.load_source(source)
        return True

    def open_file(self, initialdir: Optional[str] = None) -> None:
        if not self._confirm_replace():
            return
        t = self.t
        path = filedialog.askopenfilename(
            parent=self.root, initialdir=initialdir or self.last_dir or str(Path.home()),
            filetypes=[(t("filetypes.supported"), " ".join(TEXT_SUFFIXES + DOC_SUFFIXES)),
                       (t("filetypes.text"), " ".join(TEXT_SUFFIXES)),
                       (t("filetypes.documents"), " ".join(DOC_SUFFIXES)),
                       (t("filetypes.all"), "*")])
        if path:
            self.open_path(path)

    def open_drive(self) -> None:
        root = gdrive.default_root()
        if root is None:
            messagebox.showinfo(self.t("drive.not_found.title"), self.t("drive.not_found"), parent=self.root)
            return
        self.open_file(initialdir=str(root))

    def paste_clipboard(self) -> None:
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            text = ""
        if not text:
            messagebox.showinfo(self.t("error.title"), self.t("clipboard.empty"), parent=self.root)
            return
        if not self._confirm_replace():
            return
        self.cancel()
        self.session.load(None)
        self._set_text(text)
        self.session.editor_changed(text)
        self.session.dirty = True
        self._render_results()
        self._refresh_source_label()
        self._refresh_state()

    def load_example(self, key: str) -> None:
        if not self._confirm_replace():
            return
        name = dict(EXAMPLES)[key]
        path = resources.resource_path(f"data/examples/{name}")
        try:
            source = inputs.load_file(path, kind=inputs.KIND_EXAMPLE)
        except InputError as exc:
            self.error(exc)
            return
        from dataclasses import replace
        self.load_source(replace(source, storage="bundled_example", name=name))

    def clear(self) -> None:
        self.cancel()
        self.session.clear()
        self._set_text("")
        self.key_var.set("")
        self.key_label_var.set("")
        self.demo_key_active = False
        self.text.tag_remove("otherpart", "1.0", "end")
        self._render_results()
        self._refresh_source_label()
        self._refresh_options()
        self._refresh_state()

    def _on_modified(self, _event=None) -> None:
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        if self._loading:
            return
        self.mapper = None
        self.text.tag_remove("hit", "1.0", "end")
        self.session.editor_changed(self.text.get("1.0", "end-1c"))
        self._refresh_source_label()
        self._refresh_state()

    def _refresh_source_label(self) -> None:
        t = self.t
        src = self.session.origin
        text = self.text.get("1.0", "end-1c")
        if src is None:
            label = t("source.paste") if text else t("source.none")
        else:
            name = src.name or ""
            edited = self.session.dirty
            if src.storage == "google_docs_export":
                label = t("source.gdoc", name=name)
            elif src.kind == inputs.KIND_EXAMPLE:
                label = t("source.edited_example" if edited else "source.example", name=name)
            elif src.kind == inputs.KIND_CLEANED:
                label = t("source.cleaned")
            elif src.storage == "google_drive_for_desktop":
                label = t("source.edited_file" if edited else "source.drive", name=name)
            else:
                label = t("source.edited_file" if edited else "source.file", name=name)
            if src.document is not None and not edited:
                label += " · " + t(f"format.{src.document.format}")
        self.source_label.configure(text=label)
        size = len(text.encode("utf-8", "surrogatepass"))
        self.size_label.configure(text=t("source.size", bytes=t.number(size), limit=t.number(MAX_BYTES)))
        doc = src.document if src is not None and not self.session.dirty else None
        if doc is not None and len(doc.parts) > 1:
            self.parts_label.configure(text=t("source.parts", parts=", ".join(part_name(t, p.name) for p in doc.parts)))
        elif src is not None and src.document is not None and self.session.dirty:
            self.parts_label.configure(text=t("source.parts_lost"))
        else:
            self.parts_label.configure(text="")

    # ================================================================ options
    def _toggle_key(self) -> None:
        self.key_entry.configure(show="" if self.show_key.get() else "•")

    def use_demo_key(self) -> None:
        self.key_var.set(resources.demo_key())
        self.key_label_var.set(self.t("stat.demo_key"))
        self.demo_key_active = True
        self._refresh_options()

    def _key_changed(self) -> None:
        if self.demo_key_active and self.key_var.get() != resources.demo_key():
            self.demo_key_active = False
        self._settings_changed()
        self._refresh_options()

    def _settings_changed(self) -> None:
        self.session.settings_changed()
        self._refresh_state()

    def _refresh_options(self) -> None:
        t = self.t
        note = t("options.key_hidden_note")
        if self.demo_key_active:
            note = t("options.demo_active") + " " + note
        self.key_note.configure(text=note)
        missing = engine.synthid_missing_modules()
        if missing:
            self.synthid_label.configure(text=t("options.synthid.unavailable", modules=", ".join(missing)))
        elif self.synthid_enabled.get() and self.synthid_bundle:
            self.synthid_label.configure(text=t("options.synthid.on", name=os.path.basename(self.synthid_bundle)))
        else:
            self.synthid_label.configure(text=t("options.synthid.ready"))

    # ================================================================ analysis
    def analyze(self) -> None:
        if self.session.running:
            return
        text = self.text.get("1.0", "end-1c")
        try:
            source = self.session.snapshot(text)
        except InputError as exc:
            self.error(exc)
            return
        key = self.key_var.get() or None
        request = engine.AnalysisRequest(
            source, key=key, key_label=self.key_label_var.get().strip() or None,
            demo_key=bool(key) and self.demo_key_active, synthid_bundle=self.synthid_bundle,
            run_synthid=bool(self.synthid_enabled.get() and self.synthid_bundle))
        generation = self.session.begin()
        cancel = threading.Event()
        self.cancel_event = cancel

        def work():
            try:
                result = engine.analyze(request, cancel=cancel.is_set)
            except Cancelled:
                result = "cancelled"
            except Exception as exc:  # reported in the UI, never silently dropped
                result = exc
            self.results.put((generation, result))

        threading.Thread(target=work, name="tei-analysis", daemon=True).start()
        self.status_extra = ""
        self._refresh_state()

    def cancel(self) -> None:
        if self.cancel_event is not None:
            self.cancel_event.set()
        if self.session.running:
            self.session.cancel()
            self.status_extra = self.t("state.cancelled")
            self._refresh_state()

    def _poll(self) -> None:
        try:
            while True:
                generation, result = self.results.get_nowait()
                self._finish(generation, result)
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    def _finish(self, generation: int, result) -> None:
        if not isinstance(result, AnalysisResult):
            if self.session.running_generation == generation:
                self.session.cancel()
            if result != "cancelled" and generation == self.session.generation:
                self.status_extra = self.t("state.failed", reason=self._message(result))
            self._refresh_state()
            return
        if not self.session.accept(generation, result):
            self.status_extra = self.t("state.discarded")
            self._refresh_state()
            return
        self.mapper = OffsetMapper(result.text)
        optional_failed = any(m.status == FAILED for m in result.methods)
        self.status_extra = self.t("state.optional_failed") if optional_failed else ""
        self._render_results()
        self._refresh_state()

    def _refresh_state(self) -> None:
        t = self.t
        s = self.session
        text = self.text.get("1.0", "end-1c")
        if s.running:
            msg = t("state.running")
            self.progress.pack(side="right")
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.pack_forget()
            if not text:
                msg = t("state.empty")
            elif s.is_current:
                msg = t("state.current")
            elif s.is_stale:
                msg = t("state.stale")
            else:
                msg = t("state.not_analyzed")
        if self.status_extra:
            msg = f"{self.status_extra} {msg}" if not s.running else msg
        self.state_label.configure(text=msg)
        self._refresh_panel()
        current = s.is_current and not s.running
        for key in ("export_json", "export_html"):
            self.buttons[key].state(["!disabled"] if current else ["disabled"])
        self.buttons["analyze"].state(["disabled"] if s.running or not text else ["!disabled"])
        self.buttons["cancel"].state(["!disabled"] if s.running else ["disabled"])
        self.buttons["clean"].state(["!disabled"] if text else ["disabled"])

    def _refresh_panel(self) -> None:
        """One-line overview: findings with their freshness, and the key used for them."""
        t, s, result = self.t, self.session, self.session.result
        if s.running:
            status = t("state.running")
        elif result is None:
            status = t("panel.none")
        else:
            status = t("summary.observations", count=len(result.findings))
            if s.is_stale:
                status += " " + t("panel.stale")
        key = ""
        if result is not None and not s.running:
            run = result.method(M_WORDPAIR)
            if result.settings.get("wordpair_demo_key"):
                key = t("stat.demo_key")
            elif run is not None and run.status != UNTESTED:
                key = t("panel.key")
            else:
                key = t("panel.no_key")
        self.panel_status.configure(text=status)
        self.panel_key.configure(text=key)

    # ================================================================ results
    def _render_results(self) -> None:
        t = self.t
        for tree in (self.tree, self.char_tree, self.doc_tree, self.cov_tree):
            tree.delete(*tree.get_children())
        self.item_targets.clear()
        self.item_findings.clear()
        self._set_detail([])
        result = self.session.result
        if result is None:
            self.tree.insert("", "end", text=t("findings.empty_state"))
            self._set_summary(t("summary.no_result"))
            self.doc_note.configure(text="")
            return
        for m in result.methods:
            group = result.findings_for(m.method_id)
            if m.kind == "provider_check":
                continue
            node = self.tree.insert("", "end", text=method_name(t, m.method_id),
                                    values=(t.number(sum(f.count for f in group)) if group else "", ""),
                                    open=True)
            if not group:
                label = t("findings.none") if m.status == COMPLETED else \
                    f"{status_text(t, m)} — {details_text(t, m) or outcome_text(t, m)}"
                self.tree.insert(node, "end", text=label)
                continue
            for f in group:
                first = f.occurrences[0].start if f.occurrences else ""
                fid = self.tree.insert(node, "end", text=finding_title(t, f),
                                       values=(t.number(f.count), str(first)))
                self.item_findings[fid] = f
                if f.occurrences:
                    self.item_targets[fid] = (f.occurrences[0].start, f.occurrences[0].end, f)
                for o in f.occurrences[:MAX_TREE_OCCURRENCES]:
                    oid = self.tree.insert(fid, "end", text=t("occ.row", start=o.start),
                                           values=("", f"{o.start}–{o.end}"))
                    self.item_targets[oid] = (o.start, o.end, f)
                    self.item_findings[oid] = f
                if f.count > min(len(f.occurrences), MAX_TREE_OCCURRENCES):
                    self.tree.insert(fid, "end", text=t("occ.more", count=t.number(
                        f.count - min(len(f.occurrences), MAX_TREE_OCCURRENCES))))
        # characters
        any_char = False
        for f in result.findings:
            if f.code.startswith("char."):
                any_char = True
                cid = self.char_tree.insert("", "end", values=(
                    f.details["code_point"], f.details["name"], f.details["category"], t.number(f.count),
                    ", ".join(str(o.start) for o in f.occurrences[:8])))
                if f.occurrences:
                    self.item_targets["c" + cid] = (f.occurrences[0].start, f.occurrences[0].end, f)
        if not any_char:
            self.char_tree.insert("", "end", values=("", t("chars.none"), "", "", ""))
        # document
        doc = result.source.document
        if doc is None:
            self.doc_note.configure(text=t("document.none"))
        else:
            self.doc_note.configure(text=t("document.note"))
            for p in doc.parts:
                self.doc_tree.insert("", "end", values=(t("document.part"), part_name(t, p.name),
                                                        f"{p.start}–{p.end}"))
            for meta in doc.metadata:
                self.doc_tree.insert("", "end", values=(meta.source, meta.name, meta.value))
        # coverage
        for m in result.methods:
            count = len(result.findings_for(m.method_id))
            self.cov_tree.insert("", "end", values=(method_name(t, m.method_id), status_text(t, m),
                                                    outcome_text(t, m, count), details_text(t, m)))
        self._render_summary(result)

    def _render_summary(self, result: AnalysisResult) -> None:
        t = self.t
        lines = [t("summary.heading"), ""]
        lines.append(t("summary.input", kind=t(f"kind.{result.source.kind}"),
                       bytes=t.number(result.text_bytes), chars=t.number(result.code_points)))
        lines.append(t("summary.observations", count=len(result.findings)))
        lines.append(t("report.input.text_sha") + t.colon() + " " + result.text_sha256)
        lines.append(t("report.generated") + t.colon() + " " + t.datetime(result.created_at))
        lines.append("")
        for m in result.methods:
            count = len(result.findings_for(m.method_id))
            lines.append(f"• {method_name(t, m.method_id)}{t.colon()} {status_text(t, m)} — "
                         f"{outcome_text(t, m, count)}")
        lines.append("")
        for key in ("interp.authorship", "interp.unmarked", "interp.formatting", "interp.disclosure",
                    "interp.scope"):
            lines.append(t(key))
        if result.settings.get("wordpair_demo_key"):
            lines.append(t("interp.demo_key"))
        self._set_summary("\n".join(lines))

    def _set_summary(self, text: str) -> None:
        self.summary.configure(state="normal")
        self.summary.delete("1.0", "end")
        self.summary.insert("1.0", text)
        self.summary.configure(state="disabled")

    def _set_detail(self, chunks: List[Tuple[str, str]]) -> None:
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        for text, tag in chunks:
            self.detail.insert("end", text, tag or ())
        self.detail.configure(state="disabled")

    def _finding_selected(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        item = sel[0]
        f = self.item_findings.get(item)
        target = self.item_targets.get(item)
        if f is None:
            self._set_detail([(self.t("findings.hint"), "")])
            return
        self._show_detail(f, target)
        if target:
            self.highlight(target[0], target[1])

    def _char_selected(self, _event=None) -> None:
        sel = self.char_tree.selection()
        if sel and ("c" + sel[0]) in self.item_targets:
            start, end, _ = self.item_targets["c" + sel[0]]
            self.highlight(start, end)

    def _show_detail(self, f: Finding, target) -> None:
        t = self.t
        result = self.session.result
        chunks: List[Tuple[str, str]] = [(finding_title(t, f) + "\n", "h")]
        chunks.append((f"{t('detail.method')}{t.colon()} {method_name(t, f.method_id)}\n", ""))
        chunks.append((f"{t('detail.count')}{t.colon()} {t.number(f.count)}\n", ""))
        expl = finding_explanation(t, f)
        if expl:
            chunks.append(("\n" + expl + "\n", ""))
        flags = sorted({fl for o in f.occurrences for fl in o.flags})
        lines = [flag_text(t, fl) for fl in flags]
        if f.method_id == M_STRUCTURE:
            lines += detail_value_lines(t, f, include_personal=True)
        if f.details.get("language"):
            lines.append(t("detail.language", language=f.details["language"]))
        if f.catalogue_refs:
            lines.append(t("detail.refs", refs=", ".join(map(str, f.catalogue_refs))))
        if f.truncated:
            lines.append(t("detail.truncated", shown=t.number(len(f.occurrences)), total=t.number(f.count)))
        if lines:
            chunks.append(("\n" + t("detail.flags") + t.colon() + "\n", "h"))
            chunks.extend(("• " + x + "\n", "") for x in lines)
        if target and result is not None:
            start, end, _ = target
            text = result.text
            chunks.append(("\n" + t("detail.context") + t.colon() + " " +
                           t("detail.position", start=start, end=end) + "\n", "h"))
            chunks.append(("…" + visible(text[max(0, start - 60):start], keep_newlines=False), "mono"))
            chunks.append((visible(text[start:end][:300], keep_newlines=False), "match"))
            chunks.append((visible(text[end:end + 60], keep_newlines=False) + "…\n", "mono"))
        if self.session.is_stale:
            chunks.append(("\n" + t("state.stale") + "\n", "h"))
        self._set_detail(chunks)

    def highlight(self, start: int, end: int) -> Optional[Tuple[str, str]]:
        """Select the exact occurrence in the passage. Disabled while results are stale."""
        self.text.tag_remove("hit", "1.0", "end")
        result = self.session.result
        if result is None or not self.session.is_current:
            return None
        if self.mapper is None:
            self.mapper = OffsetMapper(result.text)
        a = self.text.index(self.mapper.index(start))
        b = self.text.index(self.mapper.index(max(end, start + 1)))
        self.text.tag_add("hit", a, b)
        self.text.see(a)
        return a, b

    def copy(self) -> None:
        widget = self.root.focus_get()
        if widget in (self.tree, self.char_tree, self.doc_tree, self.cov_tree):
            sel = widget.selection()
            if sel:
                item = widget.item(sel[0])
                parts = [item.get("text", "")] + [str(v) for v in item.get("values", [])]
                self.root.clipboard_clear()
                self.root.clipboard_append("\t".join(p for p in parts if p))
            return
        if widget is not None:
            widget.event_generate("<<Copy>>")

    # ================================================================ export
    def export(self, fmt: str, path: Optional[str] = None, include_excerpts: Optional[bool] = None) -> Optional[str]:
        t = self.t
        result = self.session.result
        if result is None:
            messagebox.showinfo(t("error.title"), t("export.none"), parent=self.root)
            return None
        if not self.session.is_current or self.session.running:
            messagebox.showwarning(t("error.title"), t("export.stale"), parent=self.root)
            return None
        if include_excerpts is None:
            answer = messagebox.askyesnocancel(t("export.excerpts.title"), t("export.excerpts"), parent=self.root,
                                               default=messagebox.NO)
            if answer is None:
                return None
            include_excerpts = answer
        if path is None:
            ext = ".json" if fmt == "json" else ".html"
            path = filedialog.asksaveasfilename(
                parent=self.root, defaultextension=ext, initialfile=t("export.default_name") + ext,
                filetypes=[(t(f"filetypes.{fmt}"), "*" + ext)])
            if not path:
                return None
        try:
            text = (report.to_json_text(result, include_excerpts) if fmt == "json"
                    else report.render_html(result, t, include_excerpts))
            atomic_write_text(path, text)
        except OSError as exc:
            messagebox.showerror(t("error.title"), t("export.failed", reason=exc.strerror or type(exc).__name__),
                                 parent=self.root)
            return None
        self.status_extra = t("state.exported", name=os.path.basename(path))
        self._refresh_state()
        return path

    # ================================================================ cleaning
    def open_cleaner(self) -> None:
        text = self.text.get("1.0", "end-1c")
        if not text:
            return
        from .dialogs import CleanerDialog
        try:
            source = self.session.snapshot(text)
        except InputError as exc:
            self.error(exc)
            return
        CleanerDialog(self, source)

    def load_cleaned(self, source: inputs.SourceText, cleaned) -> None:
        new = inputs.SourceText(text=cleaned.text, kind=inputs.KIND_CLEANED, name=source.name,
                                storage="none", line_endings=inputs.detect_line_endings(cleaned.text))
        if not self._confirm_replace():
            return
        self.load_source(new)

    # ================================================================ Google Docs
    def import_gdoc(self, reference: Optional[str] = None) -> None:
        from .dialogs import gdoc_import
        gdoc_import(self, reference)

    def _gdoc_from_shortcut(self, path: str) -> bool:
        from ..documents import DocumentError, gdocs
        try:
            ref = gdocs.read_shortcut(path)
        except DocumentError as exc:
            self.error(exc)
            return False
        self.import_gdoc(f"https://docs.google.com/document/d/{ref.doc_id}/edit" +
                         (f"?resourcekey={ref.resource_key}" if ref.resource_key else ""))
        return True

    # ================================================================ dialogs
    def open_research(self) -> None:
        from .dialogs import ResearchDialog
        ResearchDialog(self)

    def show_help(self) -> None:
        from .dialogs import show_help
        show_help(self)

    def show_shortcuts(self) -> None:
        from .dialogs import show_shortcuts
        show_shortcuts(self)

    def show_about(self) -> None:
        messagebox.showinfo(self.t("menu.help.about"), self.t("about.text", version=APP_VERSION),
                            parent=self.root)

    def _message(self, exc) -> str:
        code = getattr(exc, "code", None)
        if code and self.t.has(code):
            return self.t(code, **getattr(exc, "params", {}))
        return self.t("error.generic", error=type(exc).__name__)

    def error(self, exc) -> None:
        messagebox.showerror(self.t("error.title"), self._message(exc), parent=self.root)

    def close(self) -> None:
        if self.session.dirty and self.text.get("1.0", "end-1c").strip():
            if not messagebox.askyesno(self.t("app.title"), self.t("confirm.close"), parent=self.root):
                return
        self.cancel()
        self.key_var.set("")
        self.session.clear()
        from ..documents import gdocs
        gdocs.forget_token()
        self.root.destroy()


def run(locale: Optional[str] = None) -> None:
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling")  # keep platform scaling
    except tk.TclError:
        pass
    App(root, locale)
    root.mainloop()
