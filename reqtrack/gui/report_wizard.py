"""Assistant de rapport personnalisé (SDD_REQTRACK_FR_0530_a).

Quatre étapes : (1) en-tête et sortie ; (2) sections choisies dans le registre des types de
section, réordonnables ; (3) documents, liens, colonnes, filtres, tri et options de chaque
section ; (4) récapitulatif YAML et aperçu HTML. Le résultat est un ``ReportSpec``.
Toutes les étapes sont pilotables par programme (``set_header``, ``add_section``…).
"""
from __future__ import annotations

import copy
import tempfile
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import ttk

from .. import guard
from ..compat import yaml_dump
from ..errors import ReqtrackError
from ..i18n import tr
from ..reports import RENDERERS, SECTION_BUILDERS, build_report, spec_errors
from ..reports.html_render import html_string
from ..reports.model import (COVERAGE_FILTERS, TEMPLATE_NONE, TEMPLATE_PROJECT, Filters, PageLayout, ReportSpec,
                             SectionSpec)
from .widgets import KO_COLOR, PAD, Dialogs, ParamForm, RegexField, link_scroll, portable_path, set_text, \
    split_list

STEPS = 4
LOGO_TYPES = (("Images", "*.png *.jpg *.jpeg *.gif"), ("*", "*"))
OUTPUT_TYPES = (("HTML, DOCX, XLSX", "*.html *.docx *.xlsx"), ("*", "*"))


def parse_attributes(text: str) -> dict[str, str]:
    """« nom=regex; autre=regex » → {"nom": "regex", "autre": "regex"}."""
    out: dict[str, str] = {}
    for part in str(text or "").split(";"):
        if part.strip():
            key, sep, value = part.partition("=")
            if not sep or not key.strip():
                raise ValueError(tr("gui.wizard.attr_syntax", value=part.strip()))
            out[key.strip()] = value.strip()
    return out


def format_attributes(attrs: dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in attrs.items())


def section_label(index: int, sec: SectionSpec) -> str:
    return f"{index + 1}. {sec.kind}" + (f" — {sec.title}" if sec.title else "")


class ReportWizard(tk.Toplevel):
    def __init__(self, master, project, result=None, spec: ReportSpec | None = None,
                 dialogs: Dialogs | None = None, modal: bool = True) -> None:
        super().__init__(master)
        self.title(tr("gui.wizard.title"))
        self.transient(master.winfo_toplevel())
        self.geometry("1000x700")
        self.project, self.analysis, self.dialogs, self.modal = project, result, dialogs or Dialogs(), modal
        spec = copy.deepcopy(spec) if spec is not None else ReportSpec("nouveau_rapport", format="html")
        self.sections: list[SectionSpec] = list(spec.sections)
        self.result: ReportSpec | None = None
        self.step = 0
        self.shown: int | None = None           # section affichée à l'étape 3
        self.form: dict = {}
        self.preview_path: Path | None = None
        self.step_label = ttk.Label(self, font="TkHeadingFont")
        self.step_label.pack(fill="x", padx=8, pady=(8, 0))
        self.container = ttk.Frame(self, padding=8)
        self.container.pack(fill="both", expand=True)
        self.frames = [self._step_header(spec), self._step_sections(), self._step_configure(), self._step_summary()]
        self.error_label = tk.Label(self, fg=KO_COLOR, anchor="w", justify="left", wraplength=950)
        self.error_label.pack(fill="x", padx=8)
        buttons = ttk.Frame(self, padding=8)
        buttons.pack(fill="x")
        ttk.Button(buttons, text=tr("gui.cancel"), command=self.cancel).pack(side="right")
        self.finish_button = ttk.Button(buttons, text=tr("gui.wizard.finish"), command=self.finish)
        self.finish_button.pack(side="right", padx=PAD)
        self.next_button = ttk.Button(buttons, text=tr("gui.wizard.next"), command=self.next_step)
        self.next_button.pack(side="right")
        self.prev_button = ttk.Button(buttons, text=tr("gui.wizard.prev"), command=self.prev_step)
        self.prev_button.pack(side="right", padx=PAD)
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.go_to(0)

    # ================================================================== étape 1
    def browse(self, key: str, title: str = "") -> str:
        """« … » du logo (image à ouvrir) ou de la sortie (rapport à produire), depuis le dossier du projet."""
        var = self.header[key]
        base = str(self.project.base_dir) if self.project is not None else ""
        if key == "logo":
            path = self.dialogs.ask_open_file(self, title, LOGO_TYPES, base)
        else:
            path = self.dialogs.ask_save_file(self, title, OUTPUT_TYPES, base)
        if path:
            var.set(path)
        return var.get()

    def _step_header(self, spec: ReportSpec) -> ttk.Frame:
        frame = ttk.Frame(self.container)
        frame.columnconfigure(1, weight=1)
        self.header = {k: tk.StringVar(self, getattr(spec, k) or "")
                       for k in ("name", "title", "author", "logo", "format", "output")}
        for row, key in enumerate(("name", "title", "author", "logo", "format", "output")):
            text = tr("gui.wizard.title_field") if key == "title" else tr(f"gui.wizard.{key}")
            ttk.Label(frame, text=text).grid(row=row, column=0, sticky="w", padx=PAD, pady=3)
            if key == "format":
                ttk.Combobox(frame, textvariable=self.header[key], values=[""] + list(RENDERERS), state="readonly",
                             width=10).grid(row=row, column=1, sticky="w")
                continue
            ttk.Entry(frame, textvariable=self.header[key], width=60).grid(row=row, column=1, sticky="ew")
            if key in ("logo", "output"):
                ttk.Button(frame, text="…", width=3,
                           command=lambda k=key, t=text: self.browse(k, t)).grid(row=row, column=2, padx=PAD)
        ttk.Label(frame, text=tr("gui.wizard.output_help"), foreground="#555").grid(row=6, column=1, sticky="w")
        self.page = copy.deepcopy(spec.page)
        self.template_labels = {TEMPLATE_PROJECT: tr("gui.wizard.template_project"),
                                TEMPLATE_NONE: tr("gui.wizard.template_none")}
        value = spec.page.template if spec.page is not None else TEMPLATE_PROJECT
        self.template = tk.StringVar(self, self.template_labels.get(value, value))
        ttk.Label(frame, text=tr("gui.wizard.template")).grid(row=7, column=0, sticky="w", padx=PAD, pady=3)
        ttk.Combobox(frame, textvariable=self.template, values=list(self.template_labels.values()),
                     width=58).grid(row=7, column=1, sticky="ew")
        ttk.Button(frame, text="…", width=3, command=self.browse_template).grid(row=7, column=2, padx=PAD)
        return frame

    def browse_template(self) -> None:
        base = self.project.base_dir if self.project is not None else Path.cwd()
        path = self.dialogs.ask_open_file(self, tr("gui.wizard.template"), (("Word", "*.docx *.dotx"), ("*", "*")),
                                          str(base))
        if path:
            self.template.set(portable_path(path, base))

    def template_value(self) -> str:
        """Modèle choisi : ``project``, ``none`` ou chemin (relatif au projet)."""
        raw = self.template.get().strip()
        return {label: key for key, label in self.template_labels.items()}.get(raw, raw) or TEMPLATE_PROJECT

    def _page(self) -> PageLayout | None:
        value = self.template_value()
        if self.page is None and value == TEMPLATE_PROJECT:
            return None                          # aucun réglage : YAML inchangé
        page = copy.deepcopy(self.page) or PageLayout()
        page.template = value
        return page

    def set_header(self, **values) -> None:
        for key, value in values.items():
            self.header[key].set(value or "")

    # ================================================================== étape 2
    def _step_sections(self) -> ttk.Frame:
        frame = ttk.Frame(self.container)
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(2, weight=1)
        frame.rowconfigure(1, weight=1)
        ttk.Label(frame, text=tr("gui.wizard.available")).grid(row=0, column=0, sticky="w")
        ttk.Label(frame, text=tr("gui.wizard.chosen")).grid(row=0, column=2, sticky="w")
        self.kinds = tk.Listbox(frame, exportselection=False)
        for kind in SECTION_BUILDERS:
            self.kinds.insert("end", kind)
        self.kinds.grid(row=1, column=0, sticky="nsew")
        self.kinds.bind("<<ListboxSelect>>", lambda _e: self._describe())
        self.kinds.bind("<Double-1>", lambda _e: self._on_add())
        middle = ttk.Frame(frame)
        middle.grid(row=1, column=1, padx=PAD)
        ttk.Button(middle, text=tr("gui.wizard.add") + " →", command=self._on_add).pack(fill="x", pady=2)
        ttk.Button(middle, text=tr("gui.btn.remove"), command=self._on_remove).pack(fill="x", pady=2)
        ttk.Button(middle, text=tr("gui.btn.up"), command=lambda: self._on_move(-1)).pack(fill="x", pady=2)
        ttk.Button(middle, text=tr("gui.btn.down"), command=lambda: self._on_move(1)).pack(fill="x", pady=2)
        self.chosen = tk.Listbox(frame, exportselection=False)
        self.chosen.grid(row=1, column=2, sticky="nsew")
        self.description = ttk.Label(frame, foreground="#555", wraplength=900, justify="left")
        self.description.grid(row=2, column=0, columnspan=3, sticky="ew", pady=PAD)
        return frame

    def _describe(self) -> None:
        sel = self.kinds.curselection()
        if sel:
            stype = SECTION_BUILDERS[self.kinds.get(sel[0])]
            self.description.configure(text=stype.description)

    def _fill_chosen(self) -> None:
        self.chosen.delete(0, "end")
        for i, sec in enumerate(self.sections):
            self.chosen.insert("end", section_label(i, sec))

    def add_section(self, kind: str, **config) -> int:
        if kind not in SECTION_BUILDERS:
            raise ValueError(tr("report.error.kind", index=len(self.sections) + 1, kind=kind,
                                expected=", ".join(SECTION_BUILDERS)))
        self._store_section()
        self.sections.append(SectionSpec(kind))
        index = len(self.sections) - 1
        if config:
            self.configure_section(index, **config)
        self._fill_chosen()
        return index

    def remove_section(self, index: int) -> None:
        self._store_section()
        del self.sections[index]
        self.shown = None
        self._fill_chosen()

    def move_section(self, index: int, delta: int) -> int:
        self._store_section()
        target = max(0, min(len(self.sections) - 1, index + delta))
        self.sections.insert(target, self.sections.pop(index))
        self.shown = None
        self._fill_chosen()
        self.chosen.selection_set(target)
        return target

    def _on_add(self) -> None:
        sel = self.kinds.curselection()
        if sel:
            self.add_section(self.kinds.get(sel[0]))

    def _on_remove(self) -> None:
        sel = self.chosen.curselection()
        if sel:
            self.remove_section(sel[0])

    def _on_move(self, delta: int) -> None:
        sel = self.chosen.curselection()
        if sel:
            self.move_section(sel[0], delta)

    # ================================================================== étape 3
    def _step_configure(self) -> ttk.Frame:
        frame = ttk.Frame(self.container)
        top = ttk.Frame(frame)
        top.pack(fill="x")
        ttk.Label(top, text=tr("gui.wizard.section")).pack(side="left")
        self.section_var = tk.StringVar(self)
        self.section_box = ttk.Combobox(top, textvariable=self.section_var, state="readonly", width=50)
        self.section_box.pack(side="left", padx=PAD)
        self.section_box.bind("<<ComboboxSelected>>", lambda _e: self.show_section(self.section_box.current()))
        canvas = tk.Canvas(frame, highlightthickness=0)
        scroll = ttk.Scrollbar(frame, orient="vertical")
        link_scroll(canvas, scroll)
        scroll.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True, pady=(PAD, 0))
        self.config_frame = ttk.Frame(canvas)
        self.config_frame.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.config_frame, anchor="nw")
        return frame

    def configure_section(self, index: int, **values) -> SectionSpec:
        """Modifie une section : title, documents, links, columns, filters (dict ou Filters), sort, options."""
        if self.shown == index:
            self._store_section()
        sec = self.sections[index]
        for key, value in values.items():
            if key == "filters":
                value = value if isinstance(value, Filters) else Filters.from_dict(value, "filters")
            elif key in ("documents", "links", "columns", "sort"):
                value = list(value)
            elif key == "options":
                value = dict(value)
            elif key != "title":
                raise ValueError(key)
            setattr(sec, key, value)
        if self.shown == index:
            self.show_section(index, store=False)
        self._fill_chosen()
        return sec

    def show_section(self, index: int, store: bool = True) -> None:
        if store:
            self._store_section()
        for child in self.config_frame.winfo_children():
            child.destroy()
        self.form = {}
        self.shown = index if 0 <= index < len(self.sections) else None
        self.section_box.configure(values=[section_label(i, s) for i, s in enumerate(self.sections)])
        if self.shown is None:
            self.section_var.set("")
            ttk.Label(self.config_frame, text=tr("gui.wizard.no_section")).grid(row=0, column=0)
            return
        self.section_box.current(index)
        sec = self.sections[index]
        stype = SECTION_BUILDERS[sec.kind]
        f = self.config_frame
        f.columnconfigure(1, weight=1)
        row = 0

        def label(text: str) -> None:
            ttk.Label(f, text=text).grid(row=row, column=0, sticky="nw", padx=PAD, pady=3)

        label(tr("gui.wizard.section_title"))
        self.form["title"] = tk.StringVar(self, sec.title)
        ttk.Entry(f, textvariable=self.form["title"], width=60).grid(row=row, column=1, sticky="w")
        row += 1
        for key, values in (("documents", [d.alias for d in self.project.documents]),
                            ("links", [l.label for l in self.project.links])):
            label(tr(f"gui.wizard.{key}"))
            box = tk.Listbox(f, selectmode="multiple", height=min(8, max(3, len(values))), exportselection=False)
            for value in values:
                box.insert("end", value)
                if value in getattr(sec, key):
                    box.selection_set("end")
            box.grid(row=row, column=1, sticky="w")
            self.form[key] = box
            row += 1
        if stype.columns:
            label(tr("gui.wizard.columns"))
            cols_frame = ttk.Frame(f)
            cols_frame.grid(row=row, column=1, sticky="w")
            chosen = sec.columns or list(stype.default_columns)
            self.form["columns"] = {}
            for i, col in enumerate(stype.columns):
                var = tk.BooleanVar(self, col in chosen)
                ttk.Checkbutton(cols_frame, text=col, variable=var).grid(row=i // 5, column=i % 5, sticky="w")
                self.form["columns"][col] = var
            row += 1
            if stype.prefixes:
                label(tr("gui.wizard.extra_columns", prefixes=", ".join(stype.prefixes)))
                extra = [c for c in sec.columns if c not in stype.columns]
                self.form["extra_columns"] = tk.StringVar(self, ", ".join(extra))
                ttk.Entry(f, textvariable=self.form["extra_columns"], width=60).grid(row=row, column=1, sticky="w")
                row += 1
            label(tr("gui.wizard.sort"))
            self.form["sort"] = tk.StringVar(self, ", ".join(sec.sort))
            ttk.Entry(f, textvariable=self.form["sort"], width=60).grid(row=row, column=1, sticky="w")
            row += 1
        if stype.filters:
            box = ttk.LabelFrame(f, text=tr("gui.wizard.filters"), padding=PAD)
            box.grid(row=row, column=0, columnspan=2, sticky="ew", pady=PAD)
            box.columnconfigure(1, weight=1)
            row += 1
            flt = sec.filters
            for r, key in enumerate(("id_regex", "title_regex", "text_regex")):
                ttk.Label(box, text=tr(f"gui.wizard.{key}")).grid(row=r, column=0, sticky="w", padx=PAD)
                field = RegexField(box, optional=True, width=50, show_flags=False)
                field.set(getattr(flt, key))
                field.grid(row=r, column=1, sticky="ew")
                self.form[key] = field
            simple = (("coverage", flt.coverage), ("vstatus", ", ".join(flt.vstatus)),
                      ("derivation", ", ".join(flt.derivation)), ("attributes", format_attributes(flt.attributes)))
            for r, (key, value) in enumerate(simple, start=3):
                ttk.Label(box, text=tr(f"gui.wizard.{key}")).grid(row=r, column=0, sticky="w", padx=PAD)
                self.form[key] = tk.StringVar(self, value)
                if key == "coverage":
                    ttk.Combobox(box, textvariable=self.form[key], values=COVERAGE_FILTERS, state="readonly",
                                 width=12).grid(row=r, column=1, sticky="w")
                else:
                    ttk.Entry(box, textvariable=self.form[key], width=50).grid(row=r, column=1, sticky="w")
        if stype.options:
            box = ttk.LabelFrame(f, text=tr("gui.wizard.options"), padding=PAD)
            box.grid(row=row, column=0, columnspan=2, sticky="ew", pady=PAD)
            row += 1
            keys = [f"{e.doc}:{e.id}" for e in self.analysis.graph.elements()] if self.analysis else []
            self.form["options"] = ParamForm(box, stype.options, sec.options, keys, self.dialogs)
            self.form["options"].pack(fill="x")
        ttk.Label(f, text=stype.description, foreground="#555", wraplength=850).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=PAD)

    def _store_section(self) -> None:
        """Recopie le formulaire de l'étape 3 dans la section affichée."""
        if self.shown is None or self.shown >= len(self.sections) or not self.form:
            return
        sec = self.sections[self.shown]
        stype = SECTION_BUILDERS[sec.kind]
        form = self.form
        sec.title = form["title"].get().strip()
        sec.documents = [form["documents"].get(i) for i in form["documents"].curselection()]
        sec.links = [form["links"].get(i) for i in form["links"].curselection()]
        if "columns" in form:
            cols = [c for c, var in form["columns"].items() if var.get()]
            extra = split_list(form["extra_columns"].get()) if "extra_columns" in form else []
            sec.columns = [] if (cols == list(stype.default_columns) and not extra) else cols + extra
            sec.sort = split_list(form["sort"].get())
        if "id_regex" in form:
            sec.filters = Filters(
                id_regex=form["id_regex"].pattern, title_regex=form["title_regex"].pattern,
                text_regex=form["text_regex"].pattern, attributes=parse_attributes(form["attributes"].get()),
                coverage=form["coverage"].get() or "all", vstatus=split_list(form["vstatus"].get()),
                derivation=split_list(form["derivation"].get()))
        if "options" in form:
            sec.options = form["options"].values()

    def form_errors(self) -> list[str]:
        errors = []
        for key in ("id_regex", "title_regex", "text_regex"):
            if key in self.form and not self.form[key].valid:
                errors.append(f"{key} : {self.form[key].error}")
        if "attributes" in self.form:
            try:
                parse_attributes(self.form["attributes"].get())
            except ValueError as exc:
                errors.append(str(exc))
        if "options" in self.form:
            errors += self.form["options"].errors(allow_missing=True)
        return errors

    # ================================================================== étape 4
    def _step_summary(self) -> ttk.Frame:
        frame = ttk.Frame(self.container)
        bar = ttk.Frame(frame)
        bar.pack(fill="x")
        ttk.Button(bar, text=tr("gui.wizard.preview"), command=self.preview).pack(side="left")
        self.summary_status = ttk.Label(bar, foreground="#555")
        self.summary_status.pack(side="left", padx=PAD)
        self.yaml_text = tk.Text(frame, height=25, font="TkFixedFont", state="disabled")
        self.yaml_text.pack(fill="both", expand=True, pady=(PAD, 0))
        return frame

    def spec(self) -> ReportSpec:
        if self.step == 2:
            self._store_section()
        h = {k: v.get().strip() for k, v in self.header.items()}
        return ReportSpec(h["name"], h["title"], h["author"], h["logo"], h["format"].lower(), h["output"],
                          copy.deepcopy(self.sections), self._page())

    def errors(self) -> list[str]:
        errors = self.form_errors() if self.step == 2 else []
        spec = self.spec()
        if not spec.name:
            errors.append(tr("gui.wizard.name_missing"))
        if not spec.sections:
            errors.append(tr("gui.wizard.no_section"))
        return errors + spec_errors(spec, self.project, RENDERERS)

    def summary(self) -> str:
        return yaml_dump(self.spec().to_dict())

    def preview(self, open_browser: bool = True) -> Path | None:
        """Aperçu HTML dans un fichier temporaire (jamais un document du projet)."""
        if self.analysis is None:
            self.summary_status.configure(text=tr("gui.need_analysis"))
            return None
        try:
            data = build_report(self.analysis, self.spec(), formats=RENDERERS)
            directory = Path(tempfile.mkdtemp(prefix="reqtrack_apercu_"))
            path = guard.atomic_write_text(directory / "apercu.html", html_string(data))
        except (ReqtrackError, OSError) as exc:
            self.summary_status.configure(text=str(exc))
            return None
        self.preview_path = path
        self.summary_status.configure(text=tr("gui.wizard.preview_done", path=path))
        if open_browser:
            webbrowser.open(path.as_uri())
        return path

    # ================================================================== navigation
    def go_to(self, step: int) -> None:
        if self.step == 2:
            self._store_section()
        self.step = max(0, min(STEPS - 1, step))
        for i, frame in enumerate(self.frames):
            if i == self.step:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        if self.step == 1:
            self._fill_chosen()
        elif self.step == 2:
            self.show_section(self.shown if self.shown is not None else 0, store=False)
        elif self.step == 3:
            set_text(self.yaml_text, self.summary())
            problems = self.errors()
            self.error_label.configure(text="\n".join(problems))
        if self.step != 3:
            self.error_label.configure(text="")
        self.step_label.configure(text=tr("gui.wizard.step", n=self.step + 1, total=STEPS,
                                          name=tr(f"gui.wizard.step{self.step + 1}")))
        self.prev_button.configure(state="normal" if self.step > 0 else "disabled")
        self.next_button.configure(state="normal" if self.step < STEPS - 1 else "disabled")

    def next_step(self) -> None:
        if self.step == 2 and self.form_errors():
            self.error_label.configure(text="\n".join(self.form_errors()))
            return
        self.go_to(self.step + 1)

    def prev_step(self) -> None:
        self.go_to(self.step - 1)

    def finish(self) -> bool:
        errors = self.errors()
        if errors:
            self.error_label.configure(text="\n".join(errors))
            return False
        self.result = self.spec()
        self.destroy()
        return True

    def cancel(self) -> None:
        self.result = None
        self.destroy()

    def show(self) -> ReportSpec | None:
        if self.modal:
            self.wait_visibility()
            self.grab_set()
            self.wait_window()
        return self.result
