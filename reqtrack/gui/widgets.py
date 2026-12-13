"""Widgets communs de l'IHM (SDD_REQTRACK_FR_0450_a, 0460_a).

* ``Dialogs`` — boîtes de dialogue système, remplaçables dans les essais ;
* ``Debouncer`` — exécution différée (filtres à 300 ms) ;
* ``RegexField`` — saisie d'expression régulière avec options et voyant de validité ;
* ``ScrolledTree`` — ``ttk.Treeview`` avec barres de défilement et tri par colonne ;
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
    ``optional`` : une saisie vide est valide (``get_spec`` retourne alors None).
    """

    def __init__(self, master, groups: Iterable[str] = (), any_groups: Iterable[str] = (),
                 optional: bool = False, width: int = 60, on_change: Callable[[], None] | None = None,
                 show_flags: bool = True) -> None:
        super().__init__(master)
        self.groups, self.any_groups = tuple(groups), tuple(any_groups)
        self.optional, self.on_change = optional, on_change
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
        self.message.configure(text=self.error)
        if not self.error:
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


# --------------------------------------------------------------------------- ScrolledTree
class ScrolledTree(ttk.Frame):
    """Treeview avec barres de défilement ; tri par clic sur l'en-tête si ``sortable``."""

    def __init__(self, master, columns: Iterable[tuple[str, str, int]] = (), show: str = "headings",
                 sortable: bool = False, height: int = 10, selectmode: str = "browse") -> None:
        super().__init__(master)
        self.columns = list(columns)
        ids = [c[0] for c in self.columns]
        self.tree = ttk.Treeview(self, columns=ids, show=show, height=height, selectmode=selectmode)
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
            arrow = (" ▼" if descending else " ▲") if cid == column else ""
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
