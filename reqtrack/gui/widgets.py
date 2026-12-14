"""Widgets communs de l'IHM (SDD_REQTRACK_FR_0430_a, 0450_a, 0460_a).

* ``Dialogs`` — boîtes de dialogue système, remplaçables dans les essais ;
* ``Debouncer`` — exécution différée (filtres à 300 ms) ;
* ``RegexField`` — saisie d'expression régulière avec options et voyant de validité ;
* ``ScrolledTree`` — ``ttk.Treeview`` avec barres de défilement et tri par colonne ;
* ``IdCopy`` — copie des identifiants ou des lignes complètes sélectionnés (Ctrl+C, menu contextuel) ;
* ``install_tree_expand`` — Ctrl-clic sur le signe d'un nœud : branche entière dépliée ou repliée ;
* ``ParamForm`` / ``ParamDialog`` — formulaire construit d'après une liste de ``ParamSpec`` ;
* ``ModalDialog`` / ``FormDialog`` — fenêtres modales OK / Annuler.
"""
from __future__ import annotations

import re
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Iterable

from ..core.checks import ParamSpec
from ..core.model import DEFAULT_FLAGS, FLAG_NAMES, RegexSpec
from ..i18n import MESSAGES, tr
from ..reports.builders import natural_key

PAD = 4
OK_COLOR = "#2e7d32"
KO_COLOR = "#c62828"
DERIVED_COLOR = "#7b1fa2"           # exigences dérivées (éléments, couverture, cycle en V)
GREY = "#757575"


# --------------------------------------------------------------------------- dialogues système
def _file_options(parent, title: str, filetypes=(), **options) -> dict:
    """Options d'un sélecteur de fichier, sans les valeurs vides : tkinter refuse ``filetypes=None``
    (``TypeError`` dans ``_fixoptions``), et un dossier ou un nom vide n'a pas de sens."""
    out = {"parent": parent, "title": title or ""}
    if filetypes:
        out["filetypes"] = [tuple(ft) for ft in filetypes]
    out.update({k: str(v) for k, v in options.items() if v})
    return out


def portable_path(path: str | Path, base: Path) -> str:
    """Chemin relatif au répertoire du projet s'il s'y trouve, absolu sinon. Un chemin relatif saisi
    s'entend par rapport au répertoire du projet, jamais par rapport au répertoire courant."""
    target = Path(path).expanduser()
    if not target.is_absolute():
        target = Path(base) / target
    target = target.resolve()
    try:
        return target.relative_to(Path(base).resolve()).as_posix()
    except ValueError:
        return str(target)


def unique_name(base: str, existing) -> str:
    """``base`` s'il est libre, sinon ``base_2``, ``base_3``… (premier nom absent de ``existing``)."""
    existing = set(existing)
    if base not in existing:
        return base
    n = 2
    while f"{base}_{n}" in existing:
        n += 1
    return f"{base}_{n}"


def document_filetypes() -> list[tuple[str, str]]:
    """Filtre des documents à parcourir, d'après les extracteurs enregistrés (extensions comprises) :
    tous les formats pris en charge, un filtre par extracteur, puis tous les fichiers."""
    from ..extractors import supported_extensions
    by_extractor: dict[str, list[str]] = {}
    for ext, name in supported_extensions().items():
        by_extractor.setdefault(name, []).append(f"*{ext}")
    every = " ".join(p for patterns in by_extractor.values() for p in patterns)
    out = [(tr("gui.files.documents"), every)]
    for name, patterns in by_extractor.items():
        out.append((MESSAGES.get(f"gui.files.{name}", name), " ".join(patterns)))
    out.append((tr("gui.files.all"), "*"))
    return out


class Dialogs:
    """Façade des boîtes de dialogue ; les essais la remplacent par une version scriptée."""

    def ask_open_file(self, parent, title: str = "", filetypes=(), initialdir: str = "") -> str:
        return filedialog.askopenfilename(**_file_options(parent, title, filetypes, initialdir=initialdir)) or ""

    def ask_save_file(self, parent, title: str = "", filetypes=(), initialdir: str = "", initialfile: str = "",
                      defaultextension: str = "") -> str:
        return filedialog.asksaveasfilename(**_file_options(
            parent, title, filetypes, initialdir=initialdir, initialfile=initialfile,
            defaultextension=defaultextension)) or ""

    def ask_yes_no_cancel(self, parent, title: str, message: str) -> bool | None:
        return messagebox.askyesnocancel(title, message, parent=parent)

    def ask_yes_no(self, parent, title: str, message: str) -> bool:
        return bool(messagebox.askyesno(title, message, parent=parent))

    def show_error(self, parent, title: str, message: str) -> None:
        messagebox.showerror(title, message, parent=parent)

    def show_info(self, parent, title: str, message: str) -> None:
        messagebox.showinfo(title, message, parent=parent)


# --------------------------------------------------------------------------- utilitaires
class Debouncer:
    """Appelle ``func`` ``delay`` ms après le dernier ``trigger`` ; ``flush`` l'exécute aussitôt."""

    def __init__(self, widget: tk.Misc, delay: int, func: Callable[[], None]) -> None:
        self.widget, self.delay, self.func = widget, delay, func
        self._job: str | None = None
        # Un appel différé qui survivrait au widget viserait une commande Tcl détruite.
        widget.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event) -> None:
        if event.widget is self.widget:
            self.cancel()

    @property
    def pending(self) -> bool:
        return self._job is not None

    def trigger(self, *_args) -> None:
        self.cancel()
        self._job = self.widget.after(self.delay, self._fire)

    def cancel(self) -> None:
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def _fire(self) -> None:
        self._job = None
        self.func()

    def flush(self) -> None:
        if self._job is not None:
            self.cancel()
            self.func()


def set_text(widget: tk.Text, text: str, readonly: bool = True) -> None:
    """Remplace le contenu d'un ``tk.Text`` (laissé en lecture seule si demandé)."""
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    if readonly:
        widget.configure(state="disabled")


def split_list(value: str) -> list[str]:
    """« a, b ,c » → ["a", "b", "c"]."""
    return [v.strip() for v in str(value or "").split(",") if v.strip()]


def regex_error(pattern: str, flags: int = 0, groups: Iterable[str] = ()) -> str:
    """Message d'erreur d'une expression (vide si valide et si les groupes requis existent)."""
    try:
        compiled = re.compile(pattern, flags)
    except re.error as exc:
        pos = f" (position {exc.pos})" if exc.pos is not None else ""
        return tr("rule.syntax", error=exc.msg) + pos
    groups = tuple(groups)
    missing = [g for g in groups if g not in compiled.groupindex]
    if missing:
        return tr("rule.group_missing", group=missing[0])
    return ""


# --------------------------------------------------------------------------- RegexField
class RegexField(ttk.Frame):
    """Expression régulière + cases d'options + voyant mis à jour à chaque frappe.

    ``groups`` : groupes nommés exigés ; ``any_groups`` : au moins l'un d'eux exigé ;
    ``optional`` : une saisie vide est valide (``get_spec`` retourne alors None) ;
    ``quiet_empty`` : une saisie vide reste invalide, mais sans message (formulaire vierge d'une liste
    de règles : voyant gris seulement).
    """

    def __init__(self, master, groups: Iterable[str] = (), any_groups: Iterable[str] = (),
                 optional: bool = False, width: int = 60, on_change: Callable[[], None] | None = None,
                 show_flags: bool = True, quiet_empty: bool = False) -> None:
        super().__init__(master)
        self.groups, self.any_groups = tuple(groups), tuple(any_groups)
        self.optional, self.on_change, self.quiet_empty = optional, on_change, quiet_empty
        self.var = tk.StringVar(self)
        self.flag_vars = {name: tk.BooleanVar(self, name in DEFAULT_FLAGS) for name in FLAG_NAMES}
        self.indicator = tk.Label(self, text="●", width=2)
        self.indicator.grid(row=0, column=0, sticky="w")
        self.entry = ttk.Entry(self, textvariable=self.var, width=width, font="TkFixedFont")
        self.entry.grid(row=0, column=1, sticky="ew", padx=(0, PAD))
        self.columnconfigure(1, weight=1)
        flags = ttk.Frame(self)
        if show_flags:
            flags.grid(row=0, column=2, sticky="e")
        for i, name in enumerate(FLAG_NAMES):
            ttk.Checkbutton(flags, text=name[0], variable=self.flag_vars[name],
                            command=self.validate).grid(row=0, column=i, padx=(4, 0))
        self.message = tk.Label(self, anchor="w", fg=KO_COLOR, justify="left")
        self.message.grid(row=1, column=1, columnspan=2, sticky="ew")
        self.error = ""
        self.var.trace_add("write", lambda *_: self.validate())
        self.validate()

    # ------------------------------------------------------------------ valeur
    @property
    def pattern(self) -> str:
        return self.var.get()

    @property
    def flags(self) -> list[str]:
        return [name for name in FLAG_NAMES if self.flag_vars[name].get()]

    def flag_value(self) -> int:
        return RegexSpec("", self.flags).flag_value()

    def set(self, pattern: str, flags: Iterable[str] | None = None) -> None:
        if flags is not None:
            chosen = set(flags)
            for name, var in self.flag_vars.items():
                var.set(name in chosen)
        self.var.set(pattern or "")
        self.validate()

    def set_spec(self, spec: RegexSpec | None) -> None:
        if spec is None:
            self.set("", DEFAULT_FLAGS)
        else:
            self.set(spec.pattern, spec.flags)

    def get_spec(self) -> RegexSpec | None:
        if not self.pattern and self.optional:
            return None
        return RegexSpec(self.pattern, self.flags)

    @property
    def valid(self) -> bool:
        return not self.error

    # ------------------------------------------------------------------ validation
    def validate(self) -> bool:
        pattern = self.pattern
        if not pattern:
            self.error = "" if self.optional else tr("gui.regex.empty")
        else:
            self.error = regex_error(pattern, self.flag_value(), self.groups)
            if not self.error and self.any_groups:
                names = re.compile(pattern, self.flag_value()).groupindex
                if not any(g in names for g in self.any_groups):
                    self.error = tr("rule.groups_missing", groups=" / ".join(self.any_groups))
        color = GREY if not pattern else (KO_COLOR if self.error else OK_COLOR)
        self.indicator.configure(fg=color)
        quiet = not pattern and self.quiet_empty
        self.message.configure(text="" if quiet else self.error)
        if not self.error or quiet:
            self.message.grid_remove()
        else:
            self.message.grid()
        if self.on_change is not None:
            self.on_change()
        return not self.error


# --------------------------------------------------------------------------- défilement
def link_scroll(widget, vertical=None, horizontal=None, commands: bool = True) -> None:
    """Relie un widget à ses barres de défilement par des commandes Tcl, sans rappel Python : le
    défilement et le redimensionnement n'attendent pas le GIL tenu par une analyse en arrière-plan
    (SDD_REQTRACK_NFR_0040_a). ``commands=False`` garde les commandes des barres (rappels propres)."""
    for bar, axis in ((vertical, "y"), (horizontal, "x")):
        if bar is None:
            continue
        widget.configure(**{f"{axis}scrollcommand": f"{bar} set"})
        if commands:
            bar.configure(command=f"{widget} {axis}view")


# --------------------------------------------------------------------------- listes ouvertes vers le haut
# ttk place la liste d'une liste déroulante sous son champ (au-dessus seulement si elle sort de l'écran).
# PlacePopdown est redéfinie une fois par interpréteur : une liste marquée s'ouvre au-dessus de son champ,
# ou dessous s'il n'y a pas la place au-dessus ; les autres gardent le placement d'origine.
_UPWARD_TCL = r"""
namespace eval ::reqtrack {}
if {![llength [info procs ::reqtrack::PlacePopdownBelow]]
        && [llength [info procs ::ttk::combobox::PlacePopdown]]} {
    rename ::ttk::combobox::PlacePopdown ::reqtrack::PlacePopdownBelow
    proc ::ttk::combobox::PlacePopdown {cb popdown} {
        if {![info exists ::reqtrack::upward($cb)]} {
            return [::reqtrack::PlacePopdownBelow $cb $popdown]
        }
        set x [winfo rootx $cb]
        set y [winfo rooty $cb]
        set w [winfo width $cb]
        set h [winfo height $cb]
        set style [$cb cget -style]
        if {$style eq {}} { set style TCombobox }
        foreach var {x y w h} delta [ttk::style lookup $style -postoffset {} {0 0 0 0}] {
            incr $var $delta
        }
        set H [winfo reqheight $popdown]
        if {$y - $H < 0} {
            return [::reqtrack::PlacePopdownBelow $cb $popdown]
        }
        wm geometry $popdown ${w}x${H}+${x}+[expr {$y - $H}]
    }
}
"""


def open_upward(combo: ttk.Combobox) -> ttk.Combobox:
    """La liste de ``combo`` s'ouvrira au-dessus du champ (dessous faute de place au-dessus de l'écran)."""
    combo.tk.eval(_UPWARD_TCL)
    name = f"::reqtrack::upward({combo})"
    combo.tk.call("set", name, 1)

    def forget(_event=None) -> None:
        try:
            combo.tk.call("unset", "-nocomplain", name)
        except tk.TclError:                                    # pragma: no cover - interpréteur détruit
            pass
    combo.bind("<Destroy>", forget, add="+")
    return combo


def opens_upward(combo: ttk.Combobox) -> bool:
    return bool(int(combo.tk.eval(f"info exists {{::reqtrack::upward({combo})}}")))


# --------------------------------------------------------------------------- contenu à ascenseur vertical
SELF_SCROLLING = frozenset({"Treeview", "Text", "Listbox", "Canvas", "TCombobox", "Scrollbar", "TScrollbar",
                            "Spinbox", "TSpinbox"})


class VScrollFrame(ttk.Frame):
    """Contenu à ascenseur vertical. Le contenu (``set_content``, enfant de ``canvas``) prend la largeur
    visible et une hauteur égale au plus grand de la hauteur visible et de ``min_height()`` ; l'ascenseur,
    à droite, n'apparaît que si le contenu dépasse. La molette fait défiler le contenu, sauf au-dessus d'un
    widget qui défile lui-même ou d'une autre fenêtre."""

    WHEEL_UNITS = 3

    def __init__(self, master, min_height: Callable[[], int] | None = None) -> None:
        super().__init__(master)
        self.min_height = min_height
        self.vbar = ttk.Scrollbar(self, orient="vertical")
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, takefocus=0, yscrollincrement=20)
        self.canvas.pack(side="left", fill="both", expand=True)
        link_scroll(self.canvas, self.vbar)
        self.content: tk.Misc | None = None
        self._item = None
        self._size: tuple[int, int] = (0, 0)
        self._job = None
        self._bar_shown = False
        self.bind("<Configure>", lambda _e: self.relayout())
        self._register_wheel()

    # Molette : une seule liaison « all » par interpréteur, qui sert tous les cadres vivants (une liaison
    # par cadre s'accumulerait à chaque ouverture d'une fenêtre).
    def _register_wheel(self) -> None:
        root = self._root()
        frames = getattr(root, "_reqtrack_vscroll", None)
        if frames is None:
            frames = root._reqtrack_vscroll = {}
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                root.bind_all(seq, lambda e, r=root: VScrollFrame._dispatch_wheel(r, e), add="+")
        frames[str(self.canvas)] = self

    def set_content(self, widget) -> None:
        self.content = widget
        self._item = self.canvas.create_window(0, 0, window=widget, anchor="nw")
        # Hauteur demandée qui change (un message d'erreur apparaît) : avec l'ascenseur, le contenu sans
        # ``min_height`` garde sa hauteur naturelle et reçoit <Configure> ; sans ascenseur, sa hauteur est
        # imposée et ce sont ses enfants qui sont redimensionnés.
        for child in (widget, *widget.winfo_children()):
            child.bind("<Configure>", lambda _e: self.schedule(), add="+")
        self.relayout()

    def wanted_height(self) -> int:
        if self.min_height is not None:
            return int(self.min_height())
        return self.content.winfo_reqheight() if self.content is not None else 0

    @property
    def scrolling(self) -> bool:
        """Vrai si le contenu dépasse la hauteur visible (ascenseur affiché)."""
        return self._bar_shown

    def relayout(self, wanted: int | None = None) -> None:
        """Ajuste le contenu à la taille visible et à la hauteur demandée ``wanted`` (par défaut
        ``min_height()``) ; affiche ou masque l'ascenseur. Les dimensions sont celles du cadre, que l'ascenseur
        ne change pas : le contenu reçoit d'emblée sa largeur définitive."""
        if self._item is None:
            return
        width, height = self.winfo_width(), self.winfo_height()
        if width <= 1 or height <= 1:
            return
        wanted = self.wanted_height() if wanted is None else wanted
        show = wanted > height
        if show != self._bar_shown:
            self._bar_shown = show
            if show:
                self.vbar.pack(side="right", fill="y", before=self.canvas)
            else:
                self.vbar.pack_forget()
        if show:
            width -= self.vbar.winfo_reqwidth()
        size = (width, max(height, wanted))
        if size != self._size:
            self._size = size
            natural = show and self.min_height is None        # hauteur 0 : celle que demande le contenu
            self.canvas.itemconfigure(self._item, width=size[0], height=0 if natural else size[1])
            self.canvas.configure(scrollregion=(0, 0, size[0], size[1]))
        if not show:
            self.canvas.yview_moveto(0)

    def schedule(self) -> None:
        """Ajustement différé : les hauteurs demandées ne sont connues qu'au prochain passage de Tk."""
        if self._job is None:
            self._job = self.after_idle(self._run_job)

    def _run_job(self) -> None:
        self._job = None
        self.relayout()

    def destroy(self) -> None:
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        getattr(self._root(), "_reqtrack_vscroll", {}).pop(str(self.canvas), None)
        super().destroy()

    def scroll(self, units: int) -> None:
        if self.scrolling:
            self.canvas.yview_scroll(units, "units")

    def see(self, widget) -> None:
        """Fait défiler le contenu pour que ``widget`` (descendant du contenu) soit visible, si possible
        en entier ; rien ne bouge s'il l'est déjà."""
        if not self.scrolling or self.content is None:
            return
        top = widget.winfo_rooty() - self.content.winfo_rooty()
        bottom = top + widget.winfo_height()
        total = max(self._size[1], 1)
        shown = self.canvas.winfo_height()
        first = self.canvas.canvasy(0)
        step = max(int(float(self.canvas.cget("yscrollincrement") or 1)), 1)   # Tk arrondit à ce pas
        if top < first:
            target = top // step * step
        elif bottom > first + shown:
            target = min(top // step * step, -(-(bottom - shown) // step) * step)
        else:
            return
        self.canvas.yview_moveto(max(0, target) / total)

    def _on_wheel(self, event) -> None:
        down = event.num == 5 or (event.num != 4 and getattr(event, "delta", 0) < 0)
        self.scroll(self.WHEEL_UNITS if down else -self.WHEEL_UNITS)

    @staticmethod
    def _dispatch_wheel(root, event) -> None:
        """Molette sur ``event.widget`` : défile le plus proche cadre englobant qui a un ascenseur, sauf
        au-dessus d'un widget qui défile lui-même (liste, texte, canevas…)."""
        widget = event.widget
        if not isinstance(widget, tk.Misc):
            return
        frames = getattr(root, "_reqtrack_vscroll", {})
        while widget is not None:
            frame = frames.get(str(widget))
            if frame is not None:
                if frame.scrolling:
                    frame._on_wheel(event)
                    return
            elif widget.winfo_class() in SELF_SCROLLING:
                return
            if isinstance(widget, (tk.Tk, tk.Toplevel)):
                return                       # une fenêtre ne fait pas défiler celle qui l'a ouverte
            widget = widget.master


# --------------------------------------------------------------------------- identifiants copiés
def copy_text(widget: tk.Misc, text: str) -> None:
    """Place ``text`` dans le presse-papiers."""
    widget.clipboard_clear()
    widget.clipboard_append(text)


def column_id(tree: ttk.Treeview, column: str = "id") -> Callable[[str], str | None]:
    """Identifiant d'une ligne lu dans la colonne ``column`` (aucun si l'arbre n'a pas cette colonne)."""
    if column not in tuple(tree["columns"]):
        return lambda _iid: None

    def id_of(iid: str) -> str | None:
        value = tree.set(iid, column)
        return str(value) if value not in ("", None) else None
    return id_of


def notify_status(widget: tk.Misc, text: str) -> None:
    """Message dans la barre d'état de la fenêtre principale, si elle en a une."""
    set_status = getattr(widget._root(), "set_status", None)
    if callable(set_status):
        set_status(text)


SORT_ARROWS = (" ▲", " ▼")           # ajoutés au libellé de la colonne triée (``ScrolledTree.sort_by``)


def clean_cell(value) -> str:
    """Cellule copiée : tabulations et sauts de ligne remplacés par des espaces (une ligne par ligne)."""
    return re.sub(r"[\t\r\n]+", " ", str(value))


class IdCopy:
    """Copie des lignes sélectionnées d'un ``ttk.Treeview`` : identifiants des éléments, ou lignes complètes.

    ``id_of(iid)`` rend l'identifiant de l'élément d'une ligne, ou ``None`` (titre, document, lien) ;
    par défaut, la valeur de la colonne ``id``. Ctrl+C copie la sélection ; le clic droit ouvre le menu
    contextuel, celui de la vue (``menu``, dont les articles de copie sont placés en tête) ou le sien.

    Avec ``rows``, Ctrl+C copie les lignes complètes (colonnes affichées séparées par des tabulations,
    une ligne par ligne sélectionnée, dans l'ordre d'affichage) ; le menu propose aussi la copie avec la
    ligne des en-têtes, la copie des identifiants et « Tout sélectionner » (Ctrl+A).
    """

    def __init__(self, tree: ttk.Treeview, id_of: Callable[[str], str | None] | None = None,
                 menu: tk.Menu | None = None, rows: bool = False) -> None:
        self.tree = tree
        self.id_of = id_of or column_id(tree)
        self.rows = rows
        self.own_menu = menu is None
        self.menu = tk.Menu(tree, tearoff=False) if menu is None else menu
        entries: list[tuple[str, str, Callable, str]] = []
        if rows:
            entries += [("rows", tr("gui.copy.row"), self.copy_rows, "Ctrl+C"),
                        ("headers", tr("gui.copy.rows_headers"), self.copy_rows_with_headers, ""),
                        ("ids", tr("gui.copy.id"), self.copy, "")]
        else:
            entries.append(("ids", tr("gui.copy.id"), self.copy, "Ctrl+C"))
        self.index: dict[str, int] = {}
        for pos, (name, label, command, accel) in enumerate(entries):
            self.menu.insert_command(pos, label=label, command=command, accelerator=accel)
            self.index[name] = pos
        pos = len(entries)
        if rows:
            self.menu.insert_separator(pos)
            self.menu.insert_command(pos + 1, label=tr("gui.select_all"), command=self.select_all,
                                     accelerator="Ctrl+A")
            self.index["all"] = pos + 1
            pos += 2
            for seq in ("<Control-a>", "<Control-A>"):
                tree.bind(seq, self._on_select_all, add="+")
        if menu is None:
            tree.bind("<Button-3>", self.popup, add="+")
        else:
            self.menu.insert_separator(pos)
        self.entry = self.index["ids"]
        for seq in ("<Control-c>", "<Control-C>"):
            tree.bind(seq, self._on_key, add="+")

    # ------------------------------------------------------------------ identifiants
    def ids(self, items: Iterable[str] | None = None) -> list[str]:
        """Identifiants des lignes données, sinon de la sélection (ordre d'affichage), sans doublon."""
        out: list[str] = []
        seen: set[str] = set()
        for iid in (self.tree.selection() if items is None else items):
            try:
                value = self.id_of(iid)
            except (KeyError, IndexError, tk.TclError):
                value = None
            if value and value not in seen:
                seen.add(value)
                out.append(value)
        return out

    def copy(self, items: Iterable[str] | None = None) -> list[str]:
        """Copie les identifiants, un par ligne ; la barre d'état le confirme."""
        ids = self.ids(items)
        if ids:
            copy_text(self.tree, "\n".join(ids))
            notify_status(self.tree, tr("gui.copy.done_one", id=ids[0]) if len(ids) == 1
                          else tr("gui.copy.done_many", n=len(ids)))
        else:
            notify_status(self.tree, tr("gui.copy.nothing"))
        return ids

    # ------------------------------------------------------------------ lignes complètes
    def columns(self) -> list[str]:
        """Colonnes affichées, dans leur ordre ; ``#0`` en tête si l'arbre montre sa colonne d'arbre."""
        def option(name: str) -> list[str]:                     # valeurs Tcl (« index object ») en chaînes
            return [str(v) for v in self.tree.tk.splitlist(self.tree.cget(name))]
        shown = option("displaycolumns")
        if not shown or shown == ["#all"]:
            shown = option("columns")
        if "tree" in option("show"):
            shown.insert(0, "#0")
        return shown

    def headers(self) -> list[str]:
        """Libellés des colonnes affichées, sans la flèche de tri."""
        out = []
        for col in self.columns():
            text = str(self.tree.heading(col, "text"))
            for arrow in SORT_ARROWS:
                if text.endswith(arrow):
                    text = text[:-len(arrow)]
            out.append(clean_cell(text))
        return out

    def row_cells(self, iid: str) -> list[str]:
        """Valeurs affichées d'une ligne, dans l'ordre des colonnes affichées."""
        return [clean_cell(self.tree.item(iid, "text") if col == "#0" else self.tree.set(iid, col))
                for col in self.columns()]

    def lines(self, items: Iterable[str] | None = None, headers: bool = False) -> list[str]:
        """Lignes complètes des lignes données, sinon de la sélection, cellules séparées par des tabulations."""
        out = ["\t".join(self.headers())] if headers else []
        for iid in (self.tree.selection() if items is None else items):
            if self.tree.exists(iid):
                out.append("\t".join(self.row_cells(iid)))
        return out

    def copy_rows(self, items: Iterable[str] | None = None, headers: bool = False) -> list[str]:
        """Copie les lignes complètes (avec la ligne des en-têtes si ``headers``) ; la barre d'état le confirme."""
        items = list(self.tree.selection() if items is None else items)
        lines = self.lines(items, headers=headers) if items else []
        if lines:
            copy_text(self.tree, "\n".join(lines))
            n = len(lines) - (1 if headers else 0)
            notify_status(self.tree, tr("gui.copy.row_done") if n == 1 else tr("gui.copy.rows_done", n=n))
        else:
            notify_status(self.tree, tr("gui.copy.no_row"))
        return lines

    def copy_rows_with_headers(self) -> list[str]:
        return self.copy_rows(headers=True)

    def select_all(self) -> tuple[str, ...]:
        """Sélectionne toutes les lignes de premier niveau."""
        items = self.tree.get_children("")
        self.tree.selection_set(items)
        return items

    def _on_select_all(self, _event=None) -> str:
        self.select_all()
        return "break"

    def _on_key(self, _event=None) -> str:
        if self.rows:
            self.copy_rows()
        else:
            self.copy()
        return "break"

    # ------------------------------------------------------------------ menu contextuel
    def menu_label(self) -> str:
        n = len(self.ids())
        return tr("gui.copy.ids", n=n) if n > 1 else tr("gui.copy.id")

    def rows_label(self) -> str:
        n = len(self.tree.selection())
        return tr("gui.copy.rows", n=n) if n > 1 else tr("gui.copy.row")

    def update_menu(self) -> None:
        """Articles de copie à jour pour la sélection : nombres, grisés s'il n'y a rien à copier."""
        has_ids = bool(self.ids())
        self.menu.entryconfigure(self.entry, label=self.menu_label(),
                                 state="normal" if has_ids else "disabled")
        if self.rows:
            state = "normal" if self.tree.selection() else "disabled"
            self.menu.entryconfigure(self.index["rows"], label=self.rows_label(), state=state)
            self.menu.entryconfigure(self.index["headers"], state=state)
            self.menu.entryconfigure(self.index["all"],
                                     state="normal" if self.tree.get_children("") else "disabled")

    def select_row(self, event) -> str:
        """Ligne visée par un clic droit, sélectionnée si elle ne l'est pas ("" hors des lignes)."""
        iid = self.tree.identify_row(event.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
            self.tree.focus(iid)
        return iid

    def popup(self, event) -> None:
        if self.select_row(event):
            self.update_menu()
            self.menu.tk_popup(event.x_root, event.y_root)


# --------------------------------------------------------------------------- dépliage d'une arborescence
def tree_is_open(tree: ttk.Treeview, item: str) -> bool:
    return bool(tree.tk.getboolean(tree.item(item, "open")))


def set_open_all(tree: ttk.Treeview, item: str, flag: bool, siblings: bool = True) -> int:
    """Déplie (``flag`` vrai) ou replie ``item``, ses voisins de même parent si ``siblings``, et tous
    leurs descendants ; rend le nombre de nœuds changés.

    Comme ``ttk::treeview::OpenItem``, un nœud reçoit le focus et ``<<TreeviewOpen>>`` avant d'être ouvert :
    une vue qui remplit ses nœuds à l'ouverture les remplit, et les enfants sont relus après l'événement.
    """
    roots = list(tree.get_children(tree.parent(item))) if siblings else [item]
    stack = list(reversed(roots))
    changed = 0
    while stack:
        node = stack.pop()
        if not tree.get_children(node):
            continue
        if tree_is_open(tree, node) != flag:
            if flag:
                tree.focus(node)
                tree.event_generate("<<TreeviewOpen>>")
                tree.item(node, open=True)
            else:
                tree.item(node, open=False)
                tree.focus(node)
                tree.event_generate("<<TreeviewClose>>")
            changed += 1
        stack.extend(reversed(tree.get_children(node)))
    if tree.exists(item):
        tree.focus(item)
    return changed


_EXPAND_FLAG = "::reqtrack::tree_expand"


def install_tree_expand(widget: tk.Misc) -> None:
    """Ctrl-clic sur le signe d'ouverture d'un nœud de tout ``ttk.Treeview`` de l'interpréteur : le nœud,
    ses voisins et leurs descendants sont dépliés, ou repliés. Ailleurs, la sélection est basculée
    comme d'ordinaire (script de ``<<ToggleSelection>>``). Installé une fois par interpréteur."""
    root = widget._root()
    if int(root.tk.eval(f"info exists {_EXPAND_FLAG}")):
        return
    toggle = root.bind_class("Treeview", "<<ToggleSelection>>")

    def on_ctrl_click(event) -> str | None:
        tree = event.widget
        if isinstance(tree, ttk.Treeview):
            item = tree.identify_row(event.y)
            element = str(tree.identify_element(event.x, event.y))
            if item and element.endswith("indicator") and tree.get_children(item):
                set_open_all(tree, item, not tree_is_open(tree, item))
                return "break"
        if toggle:                           # liaison physique prioritaire : bascule de la sélection ici
            root.tk.eval(toggle.replace("%W", str(tree)).replace("%x", str(event.x)).replace("%y", str(event.y)))
        return None

    root.bind_class("Treeview", "<Control-Button-1>", on_ctrl_click)
    root.tk.eval(f"namespace eval ::reqtrack {{}}; set {_EXPAND_FLAG} 1")


# --------------------------------------------------------------------------- ScrolledTree
class ScrolledTree(ttk.Frame):
    """Treeview avec barres de défilement ; tri par clic sur l'en-tête si ``sortable``."""

    def __init__(self, master, columns: Iterable[tuple[str, str, int]] = (), show: str = "headings",
                 sortable: bool = False, height: int = 10, selectmode: str = "browse") -> None:
        super().__init__(master)
        self.columns = list(columns)
        ids = [c[0] for c in self.columns]
        self.tree = ttk.Treeview(self, columns=ids, show=show, height=height, selectmode=selectmode)
        install_tree_expand(self)
        ys = ttk.Scrollbar(self, orient="vertical")
        xs = ttk.Scrollbar(self, orient="horizontal")
        link_scroll(self.tree, ys, xs)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.sort_state: tuple[str, bool] | None = None
        for cid, label, width in self.columns:
            command = (lambda c=cid: self.sort_by(c, toggle=True)) if sortable else ""
            self.tree.heading(cid, text=label, command=command)
            self.tree.column(cid, width=width, stretch=True, anchor="w")
        if "tree" in show:
            self.tree.column("#0", width=220, stretch=True)

    def clear(self) -> None:
        children = self.tree.get_children("")
        if children:
            self.tree.delete(*children)

    def rows(self, parent: str = "") -> list[tuple]:
        return [tuple(self.tree.item(i, "values")) for i in self.tree.get_children(parent)]

    def sort_by(self, column: str, descending: bool | None = None, toggle: bool = False) -> None:
        """Trie les lignes de premier niveau (ordre naturel des identifiants)."""
        if toggle and descending is None:
            descending = bool(self.sort_state and self.sort_state[0] == column and not self.sort_state[1])
        descending = bool(descending)
        items = list(self.tree.get_children(""))
        items.sort(key=lambda i: natural_key(str(self.tree.set(i, column))), reverse=descending)
        for pos, item in enumerate(items):
            self.tree.move(item, "", pos)
        self.sort_state = (column, descending)
        for cid, label, _w in self.columns:
            arrow = SORT_ARROWS[1 if descending else 0] if cid == column else ""
            self.tree.heading(cid, text=label + arrow)


# --------------------------------------------------------------------------- ParamForm
class ParamForm(ttk.Frame):
    """Formulaire d'après des ``ParamSpec`` (str, regex, list, bool, choice, int, element, path)."""

    def __init__(self, master, params: Iterable[ParamSpec], values: dict | None = None,
                 element_values: Iterable[str] = (), dialogs: Dialogs | None = None,
                 field_width: int = 50, label_wrap: int = 0) -> None:
        """``field_width`` : largeur des champs (caractères) ; ``label_wrap`` : largeur au-delà de laquelle
        un libellé passe à la ligne (pixels, 0 : jamais), pour les panneaux étroits."""
        super().__init__(master)
        self.params = list(params)
        self.dialogs = dialogs or Dialogs()
        self.widgets: dict[str, object] = {}
        self.vars: dict[str, tk.Variable] = {}
        values = dict(values or {})
        if not self.params:
            ttk.Label(self, text=tr("gui.params.none"), foreground=GREY).grid(row=0, column=0, sticky="w")
        for row, param in enumerate(self.params):
            label = (param.label or param.name) + (" *" if param.required else "")
            ttk.Label(self, text=label, wraplength=label_wrap, justify="left").grid(row=row, column=0, sticky="nw",
                                                                                  padx=PAD, pady=2)
            value = values.get(param.name, param.default)
            self.columnconfigure(1, weight=1)
            if param.kind == "bool":
                var = tk.BooleanVar(self, bool(value))
                ttk.Checkbutton(self, variable=var).grid(row=row, column=1, sticky="w")
                self.vars[param.name] = var
            elif param.kind == "regex":
                field = RegexField(self, optional=not param.required, width=min(40, field_width))
                field.set(str(value or ""))
                field.grid(row=row, column=1, sticky="ew")
                self.widgets[param.name] = field
            elif param.kind == "choice":
                var = tk.StringVar(self, "" if value is None else str(value))
                choices = ([] if param.required else [""]) + [str(c) for c in param.choices]
                ttk.Combobox(self, textvariable=var, values=choices, state="readonly",
                             width=min(30, field_width)).grid(row=row, column=1, sticky="w")
                self.vars[param.name] = var
            elif param.kind == "element":
                var = tk.StringVar(self, "" if value is None else str(value))
                ttk.Combobox(self, textvariable=var, values=list(element_values),
                             width=field_width).grid(row=row, column=1, sticky="ew")
                self.vars[param.name] = var
            else:
                if param.kind == "list" and isinstance(value, (list, tuple)):
                    value = ", ".join(map(str, value))
                var = tk.StringVar(self, "" if value is None else str(value))
                ttk.Entry(self, textvariable=var, width=field_width).grid(row=row, column=1, sticky="ew")
                self.vars[param.name] = var
                if param.kind == "path":
                    ttk.Button(self, text="…", width=3,
                               command=lambda v=var, t=param.label or param.name:
                               v.set(self.dialogs.ask_open_file(self, t) or v.get())
                               ).grid(row=row, column=2)

    def set_value(self, name: str, value) -> None:
        if name in self.widgets:
            self.widgets[name].set(str(value or ""))
        elif isinstance(self.vars[name], tk.BooleanVar):
            self.vars[name].set(bool(value))
        else:
            self.vars[name].set(", ".join(map(str, value)) if isinstance(value, (list, tuple)) else
                                ("" if value is None else str(value)))

    def raw(self, name: str):
        if name in self.widgets:
            return self.widgets[name].pattern
        return self.vars[name].get()

    def errors(self, allow_missing: bool = False) -> list[str]:
        """Saisies invalides ; ``allow_missing`` tolère les paramètres obligatoires vides
        (fournis plus tard, à la génération d'un rapport)."""
        errors = []
        for param in self.params:
            raw = self.raw(param.name)
            if param.name in self.widgets and not self.widgets[param.name].valid:
                if not (allow_missing and not self.widgets[param.name].pattern):
                    errors.append(f"{param.name} : {self.widgets[param.name].error}")
            elif param.required and param.kind != "bool" and not str(raw).strip():
                if allow_missing:
                    continue
                errors.append(tr("gui.params.required", name=param.name))
            elif param.kind == "int" and str(raw).strip():
                try:
                    int(str(raw).strip())
                except ValueError:
                    errors.append(tr("gui.params.int", name=param.name))
        return errors

    def values(self) -> dict:
        """Valeurs saisies non vides, converties selon le type du paramètre."""
        out: dict = {}
        for param in self.params:
            raw = self.raw(param.name)
            if param.kind == "bool":
                if raw or param.required or param.default is not None:
                    out[param.name] = bool(raw)
                continue
            text = str(raw).strip()
            if not text:
                continue
            if param.kind == "list":
                out[param.name] = split_list(text)
            elif param.kind == "int":
                try:
                    out[param.name] = int(text)
                except ValueError:
                    out[param.name] = text
            else:
                out[param.name] = text
        return out


# --------------------------------------------------------------------------- fenêtres modales
class ModalDialog(tk.Toplevel):
    """Fenêtre modale : ``body`` à remplir ; ``ok`` valide (``validate``), ``cancel`` ferme.

    ``show`` attend la fermeture (usage interactif) ; les essais appellent ``ok``/``cancel``.
    """

    def __init__(self, master, title: str, modal: bool = True) -> None:
        super().__init__(master)
        self.title(title)
        self.transient(master.winfo_toplevel())
        self.result = None
        # boutons et message placés d'abord en bas : toujours visibles, même si le contenu déborde
        buttons = self.buttons = ttk.Frame(self, padding=(8, 0, 8, 8))
        buttons.pack(side="bottom", fill="x")
        self.error_label = tk.Label(self, fg=KO_COLOR, anchor="w", justify="left", wraplength=600)
        self.error_label.pack(side="bottom", fill="x", padx=8)
        self.body = ttk.Frame(self, padding=8)
        self.body.pack(fill="both", expand=True)
        ttk.Button(buttons, text=tr("gui.cancel"), command=self.cancel).pack(side="right")
        ttk.Button(buttons, text=tr("gui.ok"), command=self.ok).pack(side="right", padx=PAD)
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda _e: self.cancel())
        self.modal = modal

    def validate(self):
        """Retourne la valeur résultat ; lève ValueError(message) si la saisie est invalide."""
        return True

    def ok(self) -> bool:
        try:
            value = self.validate()
        except ValueError as exc:
            self.error_label.configure(text=str(exc))
            return False
        self.result = value
        self.destroy()
        return True

    def cancel(self) -> None:
        self.result = None
        self.destroy()

    def show(self):
        if self.modal:
            self.wait_visibility()
            self.grab_set()
            self.wait_window()
        return self.result


class FormDialog(ModalDialog):
    """Formulaire simple : ``fields`` = [(clé, libellé, nature, choix)], nature parmi
    entry | combo | readonly | check | file | savefile | regex. Pour file et savefile, le 4ᵉ élément
    est le filtre du sélecteur ; ``base_dir`` résout un chemin relatif et sert de dossier initial."""

    def __init__(self, master, title: str, fields: Iterable[tuple], values: dict | None = None,
                 dialogs: Dialogs | None = None, validator: Callable[[dict], None] | None = None,
                 modal: bool = True, base_dir=None) -> None:
        super().__init__(master, title, modal)
        self.dialogs = dialogs or Dialogs()
        self.validator = validator
        self.base_dir = base_dir
        self.vars: dict[str, tk.Variable] = {}
        self.regex: dict[str, RegexField] = {}
        values = dict(values or {})
        self.body.columnconfigure(1, weight=1)
        for row, field in enumerate(fields):
            key, label, kind = field[:3]
            choices = field[3] if len(field) > 3 else ()
            ttk.Label(self.body, text=label).grid(row=row, column=0, sticky="nw", padx=PAD, pady=2)
            if kind == "check":
                var = tk.BooleanVar(self, bool(values.get(key, False)))
                ttk.Checkbutton(self.body, variable=var).grid(row=row, column=1, sticky="w")
            elif kind == "regex":
                rf = RegexField(self.body, optional=False, width=50)
                rf.set(str(values.get(key, "")))
                rf.grid(row=row, column=1, columnspan=2, sticky="ew")
                self.regex[key] = rf
                continue
            else:
                var = tk.StringVar(self, str(values.get(key, "") or ""))
                if kind in ("combo", "readonly"):
                    ttk.Combobox(self.body, textvariable=var, values=list(choices), width=48,
                                 state="readonly" if kind == "readonly" else "normal"
                                 ).grid(row=row, column=1, sticky="ew")
                else:
                    ttk.Entry(self.body, textvariable=var, width=50).grid(row=row, column=1, sticky="ew")
                if kind in ("file", "savefile"):
                    ttk.Button(self.body, text="…", width=3,
                               command=lambda k=key, n=kind, t=label, f=choices: self.browse(k, n, t, f)
                               ).grid(row=row, column=2)
            self.vars[key] = var

    def start_dir(self, value: str) -> str:
        """Dossier initial du sélecteur : celui du fichier saisi (résolu par rapport à ``base_dir``)
        s'il existe, sinon ``base_dir``."""
        base = Path(self.base_dir) if self.base_dir else None
        if value.strip():
            current = Path(value).expanduser()
            if not current.is_absolute() and base is not None:
                current = base / current
            if current.parent.is_dir():
                return str(current.parent)
        return str(base) if base is not None else ""

    def browse(self, key: str, kind: str = "file", title: str = "", filetypes=()) -> str:
        """Bouton « … » : choisit un fichier ; un abandon conserve la valeur saisie."""
        var = self.vars[key]
        initial = self.start_dir(var.get())
        if kind == "file":
            path = self.dialogs.ask_open_file(self, title, filetypes, initial)
        else:
            path = self.dialogs.ask_save_file(self, title, filetypes, initial)
        if path:
            var.set(path)
        return var.get()

    def set(self, key: str, value) -> None:
        if key in self.regex:
            self.regex[key].set(str(value))
        else:
            self.vars[key].set(value)

    def values(self) -> dict:
        out = {k: v.get() for k, v in self.vars.items()}
        out.update({k: rf.pattern for k, rf in self.regex.items()})
        return out

    def validate(self):
        for key, rf in self.regex.items():
            if not rf.valid:
                raise ValueError(f"{key} : {rf.error}")
        values = self.values()
        if self.validator is not None:
            self.validator(values)
        return values


class ParamDialog(ModalDialog):
    """Saisie des paramètres d'une section ou d'une vérification."""

    def __init__(self, master, title: str, params: Iterable[ParamSpec], values: dict | None = None,
                 element_values: Iterable[str] = (), modal: bool = True) -> None:
        super().__init__(master, title, modal)
        self.form = ParamForm(self.body, params, values, element_values)
        self.form.pack(fill="both", expand=True)

    def validate(self):
        errors = self.form.errors()
        if errors:
            raise ValueError("\n".join(errors))
        return self.form.values()
