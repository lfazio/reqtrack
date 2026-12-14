"""Onglet Éléments (SDD_REQTRACK_FR_0470_a, SDD_REQTRACK_FR_0720_a).

Arbre document → éléments, rempli à l'ouverture de chaque document (réactivité sur les grands
projets) ; filtre regex différé de 300 ms (identifiant, titre, texte, section) et filtre de
dérivation ; section et révisions en colonnes ; détail en lecture seule, tableaux et images de
l'élément compris. Anomalies (SDD_REQTRACK_FR_0470_a) : décompte par sévérité en colonne, fond de
ligne selon la plus grave, filtre « Avec anomalie » et panneau des anomalies de la sélection.
"""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk

from ..core.checks import Issue, issues_by_element, severity_counts, worst_severity
from ..core.model import Derivation, Element
from ..core.richtext import element_blocks, uses_style_prefix
from ..i18n import tr
from .base import Tab
from .issues_tab import SEVERITY_COLORS
from .rich_view import RichRenderer
from .widgets import DERIVED_COLOR, KO_COLOR, OK_COLOR, PAD, Debouncer, IdCopy, ScrolledTree, set_text

FILTER_DELAY = 300
ALL = "*"
# fond d'une ligne selon sa plus grave anomalie : couleurs de l'onglet Anomalies, éclaircies
ISSUE_BACKGROUNDS = {"error": "#fddede", "warning": "#ffe9cc"}
PANEL_COLUMNS = ("severity", "code", "element", "message", "location")


def counts_label(issues) -> str:
    """Décompte des anomalies par sévérité, de la plus grave à la moins grave : « 1 E · 2 A »."""
    return " · ".join(f"{n} {tr(f'gui.sev_short.{sev}')}" for sev, n in severity_counts(issues).items())


def status_label(result, element: Element) -> str:
    status = result.vv.status(element.key) if result is not None else None
    return status.label if status is not None else ""


def element_detail(result, element: Element) -> str:
    """Texte du panneau de détail d'un élément (lecture seule)."""
    before, after = element_detail_parts(result, element)
    return "\n".join(before + [element.text] + after)


def element_detail_parts(result, element: Element) -> tuple[list[str], list[str]]:
    """Lignes du détail avant et après le texte de l'élément (le texte peut être rendu enrichi)."""
    g = result.graph
    lines = [f"{element.doc}:{element.id} — {element.title}",
             tr("gui.detail.location", location=element.location.label() or "—")]
    if element.section:
        lines.append(tr("gui.detail.section", section=element.section))
    if element.revisions:
        lines.append(tr("gui.detail.revisions", count=element.revisions,
                        authors=", ".join(element.revision_authors) or "?"))
    if element.derivation is not None:
        line = tr("gui.detail.derivation", derivation=element.derivation.value)
        dt = g.doc_type(element.doc)
        if dt is not None and dt.derived and dt.derived.justification_attribute:
            just = element.attr(dt.derived.justification_attribute)
            if just:
                line += " — " + tr("gui.detail.justification", text=just)
        lines.append(line)
    status = status_label(result, element)
    if status:
        lines.append(tr("gui.detail.vstatus", status=status))
    lines += ["", tr("gui.detail.text")]
    before, lines = lines, [""]
    attributes = element.all_attributes()
    if attributes:
        lines.append(tr("gui.detail.attributes"))
        lines += [f"  {k} : {', '.join(v)}" + (f"  ({tr('gui.detail.from_modifier')})" if k in element.overlay else "")
                  for k, v in attributes.items()]
        lines.append("")
    modifications = g.modifications.get(element.key, [])
    if modifications:
        lines.append(tr("gui.detail.modified_by"))
        lines += [f"  {m.doc}:{m.id} ({m.location.label() or '—'})" for m in modifications]
        lines.append("")
    lines.append(tr("gui.detail.upstream"))
    for ref in element.references or []:
        state = tr(f"gui.ref.{ref.status}") if ref.status else ""
        target = f" → {ref.resolved_doc}:{ref.current or ref.target}" if ref.resolved_doc else ""
        up = g.element((ref.resolved_doc, ref.current or ref.target)) if ref.resolved_doc else None
        up_status = f" [{status_label(result, up)}]" if up is not None and status_label(result, up) else ""
        lines.append(f"  {ref.target} ({ref.kind}) — {state}{target}{up_status}")
    if not element.references:
        lines.append("  " + tr("gui.none"))
    lines += ["", tr("gui.detail.downstream")]
    children = g.down_edges.get(element.key, [])
    lines += [f"  {e.down.doc}:{e.down.id} ({e.kind}) — {e.down.title}" for e in children]
    if not children:
        lines.append("  " + tr("gui.none"))
    return before, lines


class ElementsTab(Tab):
    key = "elements"
    title_key = "gui.tab.elements"

    def __init__(self, master, app) -> None:
        super().__init__(master, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, PAD))
        ttk.Label(bar, text=tr("gui.filter.regex")).pack(side="left")
        self.filter_var = tk.StringVar(self)
        self.filter_entry = tk.Entry(bar, textvariable=self.filter_var, width=50, font="TkFixedFont")
        self.filter_entry.pack(side="left", padx=PAD)
        self.default_bg = self.filter_entry.cget("background")
        ttk.Label(bar, text=tr("gui.filter.derivation")).pack(side="left", padx=(PAD, 0))
        self.derivation_var = tk.StringVar(self, tr("gui.all"))
        self.derivation_values = [tr("gui.all")] + [d.value for d in Derivation]
        box = ttk.Combobox(bar, textvariable=self.derivation_var, values=self.derivation_values,
                           state="readonly", width=20)
        box.pack(side="left", padx=PAD)
        box.bind("<<ComboboxSelected>>", lambda _e: self.apply_filter())
        self.issues_only_var = tk.BooleanVar(self, False)
        ttk.Checkbutton(bar, text=tr("gui.filter.issues_only"), variable=self.issues_only_var,
                        command=self.apply_filter).pack(side="left", padx=PAD)
        self.count_label = ttk.Label(bar, foreground="#555")
        self.count_label.pack(side="left", padx=PAD)
        self.filter_error = ttk.Label(bar, foreground=KO_COLOR)
        self.filter_error.pack(side="left")
        self.debouncer = Debouncer(self, FILTER_DELAY, self.apply_filter)
        self.filter_var.trace_add("write", self.debouncer.trigger)

        panes = ttk.PanedWindow(self, orient="horizontal")
        panes.pack(fill="both", expand=True)
        self.view = ScrolledTree(panes, [("title", tr("report.col.title"), 215),
                                         ("issues", tr("gui.col.issues"), 85),
                                         ("location", tr("report.col.location"), 85),
                                         ("refs", tr("gui.col.refs"), 40),
                                         ("derivation", tr("report.col.derivation"), 110),
                                         ("vstatus", tr("report.col.vstatus"), 110),
                                         ("section", tr("report.col.section"), 180),
                                         ("revisions", tr("report.col.revisions"), 70)],
                                  show="tree headings", height=25, selectmode="extended")
        self.view.tree.heading("#0", text=tr("report.col.id"))
        self.view.tree.column("#0", width=230)
        panes.add(self.view, weight=3)
        right = ttk.PanedWindow(panes, orient="vertical")
        panes.add(right, weight=2)
        self.detail = tk.Text(right, wrap="word", width=60, height=18, state="disabled", font="TkDefaultFont")
        right.add(self.detail, weight=3)
        self.detail_renderer = RichRenderer(self.detail)
        box = ttk.LabelFrame(right, text=tr("gui.elements.issues_panel"))
        right.add(box, weight=1)
        widths = {"severity": 70, "code": 120, "element": 140, "message": 420, "location": 80}
        self.panel = ScrolledTree(box, [(c, tr(f"report.col.{c}"), widths[c]) for c in PANEL_COLUMNS], height=6,
                                  selectmode="extended")
        self.panel.pack(fill="both", expand=True)
        for sev, color in SEVERITY_COLORS.items():
            self.panel.tree.tag_configure(sev, foreground=color)
        self.panel.tree.bind("<Double-1>", self._on_issue_double)
        for tag, color in (("derived", DERIVED_COLOR), ("failed", KO_COLOR), ("verified", OK_COLOR)):
            self.view.tree.tag_configure(tag, foreground=color)
        for sev, color in ISSUE_BACKGROUNDS.items():
            self.view.tree.tag_configure(f"issue_{sev}", background=color)
        self.view.tree.tag_configure("doc", font="TkHeadingFont")
        self.view.tree.bind("<<TreeviewOpen>>", self._on_open)
        self.view.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_select())
        self.view.tree.bind("<Button-3>", self._context_menu)
        self.menu = tk.Menu(self, tearoff=False)
        self.menu.add_command(label=tr("gui.btn.open_doc"), command=self.open_selected_document)
        self.menu.add_command(label=tr("gui.btn.impact"), command=self.impact_selected)
        self.menu.add_command(label=tr("gui.btn.show_in_document"), command=self.show_selected_in_document)
        self.copier = IdCopy(self.view.tree, self._element_id, menu=self.menu)
        self.panel_copier = IdCopy(self.panel.tree, self._issue_element_id, rows=True)
        self._clear_maps()
        self.pattern: re.Pattern | None = None
        self.index: dict[tuple, list[Issue]] = {}           # anomalies par élément (clé (alias, "") : document)
        self.doc_issues: dict[str, list[Issue]] = {}        # anomalies d'un document et de ses éléments
        self.issue_of: dict[str, Issue] = {}                # ligne du panneau → anomalie
        self.issue_key: dict[str, tuple] = {}               # ligne du panneau → élément ou document visé

    def _clear_maps(self) -> None:
        self.key_of: dict[str, tuple] = {}
        self.iid_of: dict[tuple, str] = {}
        self.doc_iid: dict[str, str] = {}
        self.populated: set[str] = set()

    # ------------------------------------------------------------------ filtres
    def set_filter(self, text: str | None = None, derivation: str | None = None,
                   issues_only: bool | None = None) -> None:
        """Applique immédiatement un filtre (pilotage par programme)."""
        if text is not None:
            self.filter_var.set(text)
        if derivation is not None:
            self.derivation_var.set(derivation or tr("gui.all"))
        if issues_only is not None:
            self.issues_only_var.set(issues_only)
        self.debouncer.cancel()
        self.apply_filter()

    def _compile_filter(self) -> bool:
        text = self.filter_var.get()
        try:
            self.pattern = re.compile(text, re.IGNORECASE) if text else None
        except re.error as exc:
            self.filter_entry.configure(background="#ffcdd2")
            self.filter_error.configure(text=tr("rule.syntax", error=exc.msg))
            return False
        self.filter_entry.configure(background=self.default_bg)
        self.filter_error.configure(text="")
        return True

    @property
    def filtering(self) -> bool:
        return self.pattern is not None or self.derivation_var.get() != tr("gui.all") or self.issues_only_var.get()

    def matches(self, e: Element) -> bool:
        if self.issues_only_var.get() and not self.index.get(e.key):
            return False
        wanted = self.derivation_var.get()
        if wanted != tr("gui.all") and (e.derivation is None or e.derivation.value != wanted):
            return False
        if self.pattern is None:
            return True
        return any(self.pattern.search(s) for s in (e.id, e.title, e.text, e.section))

    def visible_elements(self, alias: str) -> list[Element]:
        return [e for e in self.result.graph.elements(alias) if self.matches(e)]

    def apply_filter(self) -> None:
        if self._compile_filter():
            self.fill()

    # ------------------------------------------------------------------ remplissage
    def refresh(self, result) -> None:
        super().refresh(result)
        self.index, self.doc_issues = {}, {}
        if result is not None:
            self.index = issues_by_element(result.graph, result.issues)
            for (alias, _id), issues in self.index.items():
                self.doc_issues.setdefault(alias, []).extend(issues)
        self._compile_filter()
        self.fill()

    def fill(self) -> None:
        tree = self.view.tree
        self.view.clear()
        self._clear_maps()
        self.detail_renderer.clear()
        set_text(self.detail, "")
        self._fill_panel([])
        if self.result is None:
            self.count_label.configure(text=tr("gui.need_analysis"))
            return
        total = shown = 0
        for alias in self.result.graph.doc_order:
            if self.result.graph.is_modifier(alias):     # ses blocs complètent le document modifié
                continue
            elements = self.visible_elements(alias)
            total += len(self.result.graph.elements(alias))
            shown += len(elements)
            doc_level = self.issues_only_var.get() and self.index.get((alias, ""))
            if self.filtering and not elements and not doc_level:
                continue
            issues = self.doc_issues.get(alias, [])
            iid = tree.insert("", "end", text=f"{alias} ({len(elements)})", tags=("doc",) + self._issue_tag(issues),
                              open=False, values=("", counts_label(issues)))
            self.doc_iid[alias] = iid
            if elements:
                tree.insert(iid, "end", text="…")             # nœud factice : remplissage à l'ouverture
                if self.filtering:
                    self.populate(alias)
                    tree.item(iid, open=True)
        self.count_label.configure(text=tr("gui.count", shown=shown, total=total))

    def populate(self, alias: str) -> None:
        if alias in self.populated or alias not in self.doc_iid:
            return
        tree = self.view.tree
        parent = self.doc_iid[alias]
        tree.delete(*tree.get_children(parent))
        for e in self.visible_elements(alias):
            status = self.result.vv.status(e.key)
            tags = []
            if e.derivation is not None and e.derivation != Derivation.TRACED:
                tags.append("derived")
            if status is not None and status.value == "FAILED":
                tags.append("failed")
            elif status is not None and status.value in ("VERIFIED", "PASSED"):
                tags.append("verified")
            issues = self.index.get(e.key, [])
            iid = tree.insert(parent, "end", text=e.id, tags=tuple(tags) + self._issue_tag(issues), values=(
                e.title, counts_label(issues), e.location.label(), len(e.references),
                e.derivation.value if e.derivation is not None else "", status.label if status is not None else "",
                e.section, e.revisions or ""))
            self.key_of[iid] = e.key
            self.iid_of[e.key] = iid
        self.populated.add(alias)

    @staticmethod
    def _issue_tag(issues) -> tuple[str, ...]:
        worst = worst_severity(issues)
        return (f"issue_{worst}",) if worst in ISSUE_BACKGROUNDS else ()

    counts_label = staticmethod(counts_label)

    def _on_open(self, _event=None) -> None:
        iid = self.view.tree.focus()
        alias = next((a for a, i in self.doc_iid.items() if i == iid), None)
        if alias is not None:
            self.populate(alias)

    def rows(self, alias: str) -> list[str]:
        """Identifiants affichés sous un document (remplit le nœud si nécessaire)."""
        self.populate(alias)
        return [self.view.tree.item(i, "text") for i in self.view.tree.get_children(self.doc_iid.get(alias, ""))
                ] if alias in self.doc_iid else []

    # ------------------------------------------------------------------ sélection
    def selected_key(self) -> tuple | None:
        sel = self.view.tree.selection()
        return self.key_of.get(sel[0]) if sel else None

    def selected_keys(self) -> list[tuple]:
        """Éléments sélectionnés, dans l'ordre de l'arbre (la sélection est multiple)."""
        return [self.key_of[i] for i in self.view.tree.selection() if i in self.key_of]

    def _on_select(self) -> None:
        self._show_selection_issues()
        key = self.selected_key()
        element = self.result.graph.element(key) if key and self.result else None
        self.detail_renderer.clear()
        if element is None or not element.rich:
            set_text(self.detail, element_detail(self.result, element) if element else "")
            return
        before, after = element_detail_parts(self.result, element)
        self.detail_renderer.store = getattr(self.result, "images", None)
        self.detail_renderer.insert("\n".join(before) + "\n")
        self.detail_renderer.blocks(element_blocks(element, uses_style_prefix(self.result, element.key[0])))
        self.detail_renderer.insert("\n".join(after))

    def select(self, key: tuple) -> bool:
        if self.result is None or self.result.graph.element(key) is None:
            return False
        if key not in self.iid_of and self.filtering and not self.matches(self.result.graph.element(key)):
            self.filter_var.set("")
            self.derivation_var.set(tr("gui.all"))
            self.issues_only_var.set(False)
            self.set_filter()
        self.populate(key[0])
        iid = self.iid_of[key]
        tree = self.view.tree
        tree.item(self.doc_iid[key[0]], open=True)
        tree.selection_set(iid)
        tree.focus(iid)
        tree.see(iid)
        self._on_select()
        return True

    def select_keys(self, keys) -> bool:
        """Sélectionne plusieurs éléments (sélection multiple) ; détail du premier, anomalies de tous."""
        keys = [k for k in keys if self.result is not None and self.result.graph.element(k) is not None]
        if not keys:
            return False
        for key in keys:
            if key not in self.iid_of:
                self.select(key)            # filtre levé si nécessaire, nœud rempli
        tree = self.view.tree
        iids = [self.iid_of[k] for k in keys]
        for key in keys:
            tree.item(self.doc_iid[key[0]], open=True)
        tree.selection_set(iids)
        tree.focus(iids[0])
        tree.see(iids[0])
        self._on_select()
        return True

    def select_document(self, alias: str) -> bool:
        if self.result is not None and self.result.graph.is_modifier(alias):
            alias = self.result.graph.modifier_targets[alias]
        if alias not in self.doc_iid:
            return False
        iid = self.doc_iid[alias]
        self.populate(alias)
        self.view.tree.item(iid, open=True)
        self.view.tree.selection_set(iid)
        self.view.tree.see(iid)
        self._on_select()
        return True

    # ------------------------------------------------------------------ panneau des anomalies
    def _show_selection_issues(self) -> None:
        """Anomalies des éléments et des documents sélectionnés (un document : les siennes et celles
        de ses éléments, blocs de ses modificateurs compris)."""
        rows: list[tuple[tuple, Issue]] = []
        for iid in self.view.tree.selection():
            if iid in self.key_of:
                key = self.key_of[iid]
                rows += [(key, i) for i in self.index.get(key, [])]
                continue
            alias = next((a for a, d in self.doc_iid.items() if d == iid), None)
            if alias is not None:
                rows += [((doc, ident), i) for (doc, ident), issues in self.index.items() if doc == alias
                         for i in issues]
        self._fill_panel(rows)

    def _fill_panel(self, rows) -> None:
        self.panel.clear()
        self.issue_of, self.issue_key = {}, {}
        for n, (key, issue) in enumerate(rows):
            element = f"{issue.doc}:{issue.element}" if issue.element else issue.doc
            loc = issue.location.label() if issue.location else ""
            iid = self.panel.tree.insert("", "end", iid=str(n), tags=(issue.severity,), values=(
                issue.severity, issue.code, element, issue.message, loc))
            self.issue_of[iid] = issue
            self.issue_key[iid] = key

    def issue_rows(self) -> list[tuple]:
        """Lignes du panneau des anomalies : sévérité, code, élément, message, localisation."""
        return self.panel.rows()

    def activate_issue(self, iid: str) -> None:
        """Double clic sur une anomalie : son élément est sélectionné, à défaut son document."""
        key = self.issue_key.get(iid)
        if key is None:
            return
        if key[1] and self.select(key):
            return
        self.select_document(key[0])

    def _on_issue_double(self, event) -> None:
        iid = self.panel.tree.identify_row(event.y)
        if iid in self.issue_of:
            self.activate_issue(iid)

    def detail_text(self) -> str:
        """Texte du détail affiché, tableaux et images incorporés compris."""
        return self.detail_renderer.plain_text()

    # ------------------------------------------------------------------ menu contextuel
    def _context_menu(self, event) -> None:
        if self.copier.select_row(event):
            self.copier.update_menu()
            self.menu.tk_popup(event.x_root, event.y_root)

    def _element_id(self, iid: str) -> str | None:
        key = self.key_of.get(iid)
        return key[1] if key else None

    def _issue_element_id(self, iid: str) -> str | None:
        issue = self.issue_of.get(iid)
        return issue.element or None if issue is not None else None

    def _selected_alias(self) -> str | None:
        sel = self.view.tree.selection()
        if not sel:
            return None
        if sel[0] in self.key_of:
            return self.key_of[sel[0]][0]
        return next((a for a, i in self.doc_iid.items() if i == sel[0]), None)

    def open_selected_document(self) -> None:
        alias = self._selected_alias()
        if alias is not None:
            self.app.tab("project").open_document(alias)

    def impact_selected(self) -> None:
        key = self.selected_key()
        if key is not None:
            self.app.show_impact(key)

    def show_selected_in_document(self) -> None:
        key = self.selected_key()
        if key is not None:
            self.app.show_in_document(key)
