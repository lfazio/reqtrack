"""Onglet Conformité (SDD_REQTRACK_FR_0770_a).

Matrice de conformité d'un document de besoins : niveau attendu (capturé dans le document, en
lecture seule), niveau convenu avec le client (saisi ici, avec un commentaire), écart, statut V&V et
justification construite à partir de la traçabilité. Les accords sont modifiés en mémoire
(``project.agreements``) puis écrits, avec le projet, dans le fichier des accords : jamais dans un
document. La matrice est recalculée après chaque saisie à partir du graphe et de la V&V du dernier
résultat, sans relancer l'analyse.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..core.conformity import (ConformityRow, ConformitySummary, conformity_reports, default_config,
                               level_class, load_project_agreements, project_agreements, set_agreement)
from ..core.model import SEVERITIES, ConformityConfig
from ..core.project_io import conformity_config_issues
from ..errors import ProjectError
from ..i18n import tr
from .base import Tab
from .issues_tab import SEVERITY_COLORS
from .widgets import GREY, KO_COLOR, OK_COLOR, PAD, FormDialog, IdCopy, ScrolledTree

COLUMNS = ("id", "title", "expected", "agreed", "gap", "vstatus", "comment", "justification")
WIDTHS = {"id": 180, "title": 230, "expected": 70, "agreed": 70, "gap": 50, "vstatus": 110,
          "comment": 220, "justification": 480}
LEVEL_COLORS = {"best": OK_COLOR, "mid": "#e65100", "worst": KO_COLOR, "na": GREY, "none": "#e57373"}
ALL_LEVELS = "*"            # filtre : tous les niveaux convenus ("" : sans accord)


def filter_rows(rows: list[ConformityRow], level: str = ALL_LEVELS, gaps_only: bool = False,
                issues_only: bool = False) -> list[ConformityRow]:
    """Lignes retenues par les filtres de l'onglet."""
    return [r for r in rows
            if (level == ALL_LEVELS or r.agreed == level)
            and (not gaps_only or r.gap) and (not issues_only or r.issues)]


def summary_line(summary: ConformitySummary) -> str:
    """Synthèse d'un document : exigences, décomptes par niveau convenu, sans accord, taux, écarts."""
    levels = " · ".join(f"{level} {summary.agreed.get(level, 0)}" for level in summary.levels)
    rate = "—" if summary.rate is None else f"{summary.rate:.1f} %"
    return tr("gui.conformity.summary", total=summary.total, levels=levels, missing=summary.missing,
              rate=rate, gaps=summary.gaps, verified=summary.verified, compliant=summary.compliant)


class ConformityTab(Tab):
    key = "conformity"
    title_key = "gui.tab.conformity"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        self.reports: dict = {}
        self.alias: str | None = None
        self.row_of: dict[str, ConformityRow] = {}
        self.just_of: dict[str, tuple[str, str]] = {}
        self._justifications: dict = {}
        self._build_bar()
        self.message = ttk.Frame(self)
        self.message_label = ttk.Label(self.message, wraplength=720, justify="left")
        self.message_label.pack(anchor="w", pady=PAD)
        self.config_button = ttk.Button(self.message, text=tr("gui.conformity.configure"),
                                        command=self.on_configure)
        self.config_button.pack(anchor="w")
        self.panes = ttk.PanedWindow(self, orient="vertical")
        self.view = ScrolledTree(self.panes, [(c, tr(f"report.col.{c}"), WIDTHS[c]) for c in COLUMNS],
                                 sortable=True, height=14, selectmode="extended")
        for cls, color in LEVEL_COLORS.items():
            self.view.tree.tag_configure(cls, foreground=color)
        self.view.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_select())
        self.view.tree.bind("<Double-1>", self._on_double_row)
        self.panes.add(self.view, weight=3)
        lower = ttk.PanedWindow(self.panes, orient="horizontal")
        self.panes.add(lower, weight=2)
        lower.add(self._build_form(lower), weight=2)
        box = ttk.LabelFrame(lower, text=tr("gui.conformity.justification"), padding=PAD)
        self.just_view = ScrolledTree(box, [("status", tr("report.col.vstatus"), 120)], show="tree headings",
                                      height=8, selectmode="extended")
        self.just_view.tree.column("#0", width=420)
        self.just_view.tree.tag_configure("doc", font="TkHeadingFont")
        self.just_view.tree.bind("<Double-1>", self._on_double_just)
        self.just_view.pack(fill="both", expand=True)
        self.copier = IdCopy(self.view.tree, lambda iid: self.row_of[iid].key[1] if iid in self.row_of else None)
        self.just_copier = IdCopy(self.just_view.tree,
                                  lambda iid: self.just_of[iid][1] if iid in self.just_of else None)
        lower.add(box, weight=3)
        self._show_message(tr("gui.need_analysis"))

    # ------------------------------------------------------------------ construction
    def _build_bar(self) -> None:
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, PAD))
        ttk.Label(bar, text=tr("gui.conformity.document")).pack(side="left")
        self.doc_var = tk.StringVar(self)
        self.doc_box = ttk.Combobox(bar, textvariable=self.doc_var, state="readonly", width=14)
        self.doc_box.pack(side="left", padx=PAD)
        self.doc_box.bind("<<ComboboxSelected>>", lambda _e: self.show(self.doc_var.get()))
        ttk.Label(bar, text=tr("gui.conformity.level_filter")).pack(side="left", padx=(PAD * 2, 0))
        self.level_var = tk.StringVar(self, tr("gui.all"))
        self.level_box = ttk.Combobox(bar, textvariable=self.level_var, state="readonly", width=12)
        self.level_box.pack(side="left", padx=PAD)
        self.level_box.bind("<<ComboboxSelected>>", lambda _e: self.fill())
        self.gaps_var = tk.BooleanVar(self, False)
        self.issues_var = tk.BooleanVar(self, False)
        ttk.Checkbutton(bar, text=tr("gui.conformity.gaps_only"), variable=self.gaps_var,
                        command=self.fill).pack(side="left", padx=PAD)
        ttk.Checkbutton(bar, text=tr("gui.conformity.issues_only"), variable=self.issues_var,
                        command=self.fill).pack(side="left", padx=PAD)
        ttk.Button(bar, text=tr("gui.conformity.configure"), command=self.on_configure).pack(side="right")
        self.summary = ttk.Label(self, foreground="#555")
        self.summary.pack(fill="x", pady=(0, PAD))

    def _build_form(self, master) -> ttk.Frame:
        form = ttk.LabelFrame(master, text=tr("gui.conformity.agreement"), padding=PAD)
        form.columnconfigure(1, weight=1)
        self.form_title = ttk.Label(form, font="TkHeadingFont", wraplength=420, justify="left")
        self.form_title.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, PAD))
        ttk.Label(form, text=tr("gui.conformity.expected")).grid(row=1, column=0, sticky="w")
        self.expected_label = ttk.Label(form)
        self.expected_label.grid(row=1, column=1, sticky="w", padx=(PAD, 0))
        ttk.Label(form, text=tr("gui.conformity.agreed")).grid(row=2, column=0, sticky="w")
        self.agreed_var = tk.StringVar(self)
        self.agreed_box = ttk.Combobox(form, textvariable=self.agreed_var, state="readonly", width=16)
        self.agreed_box.grid(row=2, column=1, sticky="w", pady=2, padx=(PAD, 0))
        ttk.Label(form, text=tr("gui.conformity.comment")).grid(row=3, column=0, sticky="nw")
        self.comment = tk.Text(form, height=4, width=40, wrap="word", font="TkDefaultFont")
        self.comment.grid(row=3, column=1, sticky="nsew", pady=2, padx=(PAD, 0))
        form.rowconfigure(3, weight=1)
        ttk.Label(form, text=tr("gui.conformity.date")).grid(row=4, column=0, sticky="w")
        self.date_label = ttk.Label(form)
        self.date_label.grid(row=4, column=1, sticky="w", padx=(PAD, 0))
        ttk.Label(form, text=tr("gui.conformity.issues")).grid(row=5, column=0, sticky="nw")
        self.issues_label = ttk.Label(form, foreground=KO_COLOR, wraplength=420, justify="left")
        self.issues_label.grid(row=5, column=1, sticky="w", padx=(PAD, 0))
        buttons = ttk.Frame(form)
        buttons.grid(row=6, column=0, columnspan=2, sticky="w", pady=(PAD, 0))
        self.apply_button = ttk.Button(buttons, text=tr("gui.conformity.apply"), command=self.on_apply)
        self.apply_button.pack(side="left")
        self.adopt_button = ttk.Button(buttons, text=tr("gui.conformity.adopt"), command=self.on_adopt)
        self.adopt_button.pack(side="left", padx=PAD)
        return form

    # ------------------------------------------------------------------ état
    @property
    def config(self) -> ConformityConfig | None:
        return self.project.conformity if self.project is not None else None

    def _show_message(self, text: str, configure: bool = False) -> None:
        self.panes.pack_forget()
        self.message_label.configure(text=text)
        if configure:
            self.config_button.pack(anchor="w")
        else:
            self.config_button.pack_forget()
        self.message.pack(fill="both", expand=True)
        self.summary.configure(text="")

    def _show_matrix(self) -> None:
        self.message.pack_forget()
        self.panes.pack(fill="both", expand=True)

    def set_project(self, project) -> None:
        """Nouveau projet : matrice et filtres réinitialisés."""
        self._justifications = {}
        self.reports = {}
        self.alias = None
        self.level_var.set(tr("gui.all"))
        self.gaps_var.set(False)
        self.issues_var.set(False)

    def refresh(self, result) -> None:
        super().refresh(result)
        self._justifications = {}
        if result is not None:      # justifications de l'analyse reprises (même graphe, même V&V)
            for report in (getattr(result, "conformity", None) or {}).values():
                for row in report.rows:
                    self._justifications[row.key] = row.justification
        self.recompute()

    def recompute(self) -> None:
        """Matrice recalculée à partir des accords en mémoire du projet, du graphe et de la V&V."""
        config = self.config
        if self.result is None:
            self.reports = {}
            self._show_message(tr("gui.need_analysis"))
            return
        if config is None:
            self.reports = {}
            self._show_message(tr("gui.conformity.not_configured"), configure=True)
            return
        agreements = project_agreements(self.project)
        self.reports, issues = conformity_reports(self.project, self.result.graph, self.result.vv, agreements,
                                                  config, self._justifications)
        self._issues = issues
        if not self.reports:
            self._show_message(tr("gui.conformity.no_document", documents=", ".join(config.documents)),
                               configure=True)
            return
        self._show_matrix()
        self.doc_box.configure(values=list(self.reports))
        levels = list(config.levels)
        self.agreed_box.configure(values=levels + [tr("conformity.none_level")])
        self.level_box.configure(values=[tr("gui.all")] + levels + [tr("conformity.none_level")])
        if self.level_var.get() not in self.level_box.cget("values"):
            self.level_var.set(tr("gui.all"))
        alias = self.alias if self.alias in self.reports else next(iter(self.reports))
        self.alias = None
        self.show(alias)

    # ------------------------------------------------------------------ affichage
    def show(self, alias: str | None) -> bool:
        """Affiche la matrice d'un document concerné ; faux s'il n'en a pas."""
        if alias not in self.reports:
            return False
        keep = self.selected_keys() if alias == self.alias else []
        self.alias = alias
        self.doc_var.set(alias)
        self.fill()
        if keep:
            self.select(keep)
        return True

    def _level_filter(self) -> str:
        value = self.level_var.get()
        if value == tr("gui.all") or not value:
            return ALL_LEVELS
        return "" if value == tr("conformity.none_level") else value

    def set_filters(self, level: str | None = None, gaps_only: bool | None = None,
                    issues_only: bool | None = None) -> None:
        """``level`` : ``"*"`` tous, ``""`` sans accord, sinon un niveau ; None : inchangé."""
        if level is not None:
            self.level_var.set(tr("gui.all") if level == ALL_LEVELS
                               else tr("conformity.none_level") if level == "" else level)
        if gaps_only is not None:
            self.gaps_var.set(gaps_only)
        if issues_only is not None:
            self.issues_var.set(issues_only)
        self.fill()

    def fill(self) -> None:
        keep = self.selected_keys()
        self.view.clear()
        self.row_of = {}
        report = self.reports.get(self.alias)
        if report is None:
            return
        config = self.config
        rows = filter_rows(report.rows, self._level_filter(), self.gaps_var.get(), self.issues_var.get())
        for i, row in enumerate(rows):
            e = row.element
            vstatus = row.vstatus.label if row.vstatus is not None else ""
            agreed = row.agreed or tr("conformity.none_level")
            iid = self.view.tree.insert("", "end", iid=f"r{i}", tags=(level_class(config, row.agreed),), values=(
                e.id, e.title, row.expected or tr("report.value.unset"), agreed,
                tr("gui.yes") if row.gap else "", vstatus, row.comment, row.justification.text()))
            self.row_of[iid] = row
        if self.view.sort_state:
            self.view.sort_by(*self.view.sort_state)
        self.summary.configure(text=summary_line(report.summary) + "  —  " + tr(
            "gui.conformity.shown", shown=len(rows), total=len(report.rows)))
        if keep:
            self.select(keep)
        else:
            self._on_select()

    def rows(self) -> list[tuple]:
        """Valeurs des lignes affichées, dans l'ordre."""
        return self.view.rows()

    def summary_text(self) -> str:
        return str(self.summary.cget("text"))

    # ------------------------------------------------------------------ sélection
    def selected_rows(self) -> list[ConformityRow]:
        return [self.row_of[i] for i in self.view.tree.selection() if i in self.row_of]

    def selected_keys(self) -> list[tuple[str, str]]:
        return [r.key for r in self.selected_rows()]

    def select(self, keys) -> int:
        """Sélectionne les lignes des éléments ``keys`` (clé ou liste de clés) ; nombre de lignes retenues."""
        if isinstance(keys, tuple) and len(keys) == 2 and isinstance(keys[0], str):
            keys = [keys]
        wanted = set(map(tuple, keys))
        iids = [iid for iid, row in self.row_of.items() if row.key in wanted]
        self.view.tree.selection_set(iids)
        if iids:
            self.view.tree.see(iids[0])
        self._on_select()
        return len(iids)

    def _on_select(self) -> None:
        rows = self.selected_rows()
        self.comment.delete("1.0", "end")
        state = "normal" if rows else "disabled"
        self.apply_button.configure(state=state)
        self.adopt_button.configure(state="normal" if self._adoptable(rows) else "disabled")
        if not rows:
            self.form_title.configure(text=tr("gui.conformity.no_selection"))
            for label in (self.expected_label, self.date_label, self.issues_label):
                label.configure(text="")
            self.agreed_var.set("")
            self._fill_justification(None)
            return
        if len(rows) == 1:
            row = rows[0]
            self.form_title.configure(text=f"{row.element.id} : {row.element.title}")
            self.expected_label.configure(text=row.expected or tr("report.value.unset"))
            self.agreed_var.set(row.agreed or tr("conformity.none_level"))
            self.comment.insert("1.0", row.comment)
            date = row.date + (" — " + tr("gui.conformity.obsolete", id=row.agreed_id) if row.obsolete else "")
            self.date_label.configure(text=date)
            worst = min((SEVERITIES.index(i.severity) for i in row.issues), default=None)
            self.issues_label.configure(text="\n".join(f"[{i.severity}] {i.message}" for i in row.issues),
                                        foreground=SEVERITY_COLORS[SEVERITIES[worst]] if worst is not None else GREY)
            self._fill_justification(row)
        else:
            self.form_title.configure(text=tr("gui.conformity.selection", count=len(rows)))
            levels = {r.agreed for r in rows}
            self.expected_label.configure(text=", ".join(sorted({r.expected or "—" for r in rows})))
            self.agreed_var.set(next(iter(levels)) or tr("conformity.none_level") if len(levels) == 1 else "")
            self.date_label.configure(text="")
            self.issues_label.configure(text=tr("gui.conformity.selection_issues",
                                                count=sum(1 for r in rows if r.issues)), foreground=GREY)
            self._fill_justification(None)

    def _fill_justification(self, row: ConformityRow | None) -> None:
        tree = self.just_view.tree
        self.just_view.clear()
        self.just_of = {}
        if row is None:
            return
        just = row.justification
        if just.empty:
            tree.insert("", "end", text=tr("conformity.not_covered"), tags=("doc",))
            return
        n = 0
        for alias, elements in just.covered_by:
            parent = tree.insert("", "end", text=alias, open=True, tags=("doc",))
            for e in elements:
                status = self.result.vv.status(e.key) if self.result is not None else None
                iid = tree.insert(parent, "end", iid=f"j{n}", text=f"{e.id} : {e.title}",
                                  values=(status.label if status is not None else "",))
                self.just_of[iid] = e.key
                n += 1
        for alias, tests in just.tests:
            parent = tree.insert("", "end", text=alias, open=True, tags=("doc",))
            for t in tests:
                iid = tree.insert(parent, "end", iid=f"j{n}", text=f"{t.element.id} : {t.element.title}",
                                  values=(t.verdict.label,))
                self.just_of[iid] = t.element.key
                n += 1

    def justification_items(self) -> list[tuple[str, str, str]]:
        """(document, élément, statut) de la justification détaillée affichée."""
        out = []
        tree = self.just_view.tree
        for parent in tree.get_children(""):
            alias = tree.item(parent, "text")
            for iid in tree.get_children(parent):
                out.append((alias, tree.item(iid, "text"), (tree.item(iid, "values") or ("",))[0]))
        return out

    def _on_double_row(self, event) -> None:
        iid = self.view.tree.identify_row(event.y)
        if iid in self.row_of:
            self.app.select_element(self.row_of[iid].key)

    def _on_double_just(self, event) -> None:
        iid = self.just_view.tree.identify_row(event.y)
        if iid in self.just_of:
            self.open_justification(iid)

    def open_justification(self, iid: str) -> bool:
        """Ouvre dans l'onglet Éléments l'élément d'une ligne de la justification."""
        key = self.just_of.get(iid)
        if key is None:
            return False
        self.app.select_element(key)
        return True

    # ------------------------------------------------------------------ saisie
    def _adoptable(self, rows) -> bool:
        config = self.config
        return config is not None and any(not r.agreed and r.expected in config.levels for r in rows)

    def _commit(self, count: int, message_key: str) -> None:
        keys = self.selected_keys()
        self.recompute_report()
        self.select(keys)
        self.app.mark_modified()
        self.app.update_conformity(self.reports, self._issues, source=self)
        self.result = self.app.result
        self.app.set_status(tr(message_key, count=count))

    def recompute_report(self) -> None:
        """Recalcule la matrice (graphe et V&V inchangés) sans changer de document ni de filtres."""
        alias = self.alias
        self.reports, self._issues = conformity_reports(self.project, self.result.graph, self.result.vv,
                                                        project_agreements(self.project), self.config,
                                                        self._justifications)
        self.alias = None
        self.show(alias if alias in self.reports else next(iter(self.reports), None))

    def set_level(self, keys, level: str, comment: str = "", today: str | None = None) -> int:
        """Convient du niveau ``level`` (vide : supprime l'accord) pour les éléments ``keys``."""
        if self.result is None or self.config is None:
            return 0
        if isinstance(keys, tuple) and len(keys) == 2 and isinstance(keys[0], str):
            keys = [keys]
        if level and level not in self.config.levels:
            raise ValueError(tr("issue.conformity_invalid_agreed", value=level, allowed=", ".join(self.config.levels)))
        agreements = self._agreements()
        count = 0
        for key in keys:
            if self.result.graph.element(tuple(key)) is None:
                continue
            set_agreement(agreements, tuple(key), level, comment, today=today, graph=self.result.graph)
            count += 1
        if count:
            self.select(list(map(tuple, keys)))
            self._commit(count, "gui.conformity.applied")
        return count

    def adopt_expected(self, keys=None, today: str | None = None) -> int:
        """Convient du niveau attendu pour les lignes sans accord dont l'attendu est un niveau valide."""
        if self.result is None or self.config is None:
            return 0
        rows = (self.selected_rows() if keys is None
                else [r for rep in self.reports.values() for r in rep.rows if r.key in set(map(tuple, keys))])
        agreements = self._agreements()
        chosen = [r for r in rows if not r.agreed and r.expected in self.config.levels]
        for row in chosen:
            set_agreement(agreements, row.key, row.expected, today=today, graph=self.result.graph)
        if chosen:
            self.select([r.key for r in rows])
            self._commit(len(chosen), "gui.conformity.adopted")
        return len(chosen)

    def _agreements(self):
        if self.project.agreements is None:
            load_project_agreements(self.project)
        return self.project.agreements

    def on_apply(self) -> int:
        level = self.agreed_var.get()
        if level == tr("conformity.none_level"):
            level = ""
        elif not level:
            return 0
        return self.set_level(self.selected_keys(), level, self.comment.get("1.0", "end").strip())

    def on_adopt(self) -> int:
        return self.adopt_expected()

    # ------------------------------------------------------------------ configuration
    def configure_dialog(self, modal: bool = True) -> FormDialog:
        config = self.config or default_config(self.project, self.result.graph if self.result else None)
        aliases = [d.alias for d in self.project.documents if not d.modifies]
        fields = [("file", tr("gui.conformity.config_file"), "savefile", (("YAML", "*.yaml *.yml"), ("*", "*"))),
                  ("documents", tr("gui.conformity.config_documents"), "combo", aliases),
                  ("attribute", tr("gui.conformity.config_attribute"), "entry"),
                  ("levels", tr("gui.conformity.config_levels"), "entry"),
                  ("not_applicable", tr("gui.conformity.config_na"), "entry")]
        values = {"file": config.file, "documents": ", ".join(config.documents), "attribute": config.attribute,
                  "levels": ", ".join(config.levels), "not_applicable": config.not_applicable}
        return FormDialog(self, tr("gui.conformity.config_title"), fields, values, dialogs=self.app.dialogs,
                          validator=lambda v: self._config_from(v), modal=modal, base_dir=self.project.base_dir)

    def _config_from(self, values: dict) -> ConformityConfig:
        from .widgets import portable_path
        data = dict(values)
        data["documents"] = [a.strip() for a in str(values.get("documents", "")).split(",") if a.strip()]
        if data.get("file"):
            data["file"] = portable_path(data["file"], self.project.base_dir)
        try:
            config = ConformityConfig.from_dict(data)
        except ProjectError as exc:
            raise ValueError(str(exc)) from exc
        problems = conformity_config_issues(self.project, config)
        if problems:
            raise ValueError("\n".join(str(p) for p in problems))
        return config

    def apply_config(self, config: ConformityConfig) -> None:
        """Applique une configuration : projet modifié, accords relus, matrice recalculée."""
        self.project.conformity = config
        load_project_agreements(self.project)
        self.app.mark_modified()
        self.recompute()
        if self.result is not None and self.reports:
            self.app.update_conformity(self.reports, self._issues, source=self)
            self.result = self.app.result
        self.app.set_status(tr("gui.conformity.configured", documents=", ".join(config.documents)))

    def on_configure(self) -> None:
        if self.project is None:
            return
        dialog = self.configure_dialog()
        values = dialog.show()
        if values:
            self.apply_config(self._config_from(values))
