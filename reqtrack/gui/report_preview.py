"""Aperçu du concepteur de rapport (SDD_REQTRACK_FR_0830_a).

``ReportPreview`` affiche dans un ``tk.Text`` en lecture seule les blocs d'un rapport conçu,
calculés par ``Engine(result, spec, preview_limit=3)`` : page de garde (REQTRACK ou celle du
modèle de document, champs remplacés), titres numérotés à la couleur d'accent, fiches et
tableaux en grilles colorées par statut, contenu riche, colonnes côte à côte, sauts de page et
lignes « … et N autres ». Chaque bloc porte une marque propre à son nœud : un clic dans l'aperçu
désigne le nœud (``path_at``) et ``highlight`` surligne ce qu'un nœud a produit.

Le calcul tient sous 200 ms grâce à la limite des itérations ; s'il a dépassé ce temps, les calculs
suivants passent par un ``TaskWorker``. L'affichage se fait par tranches enchaînées par ``after``.
"""
from __future__ import annotations

import io
import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable

from ..compat import require
from ..errors import ReqtrackError
from ..i18n import tr
from ..log import logger
from ..reports.builders import report_title
from ..reports.model import (ColumnsBlock, EmbeddedBlock, FieldsBlock, FlowElement, FlowHeading, HeadingBlock,
                             ImageData, LayoutBlock, PageBreakBlock, PageLayout, ParagraphBlock, RichBlock,
                             TableBlock, TocBlock)
from ..reports.template import PREVIEW_LIMIT, Engine, global_values
from .rich_view import GRID_COLOR, RichRenderer
from .widgets import link_scroll
from .worker import TaskWorker

DEFAULT_ACCENT = "#1F3864"
STATUS_BG = {"ok": "#d9ead3", "ko": "#f4cccc", "warn": "#fff2cc"}
HIGHLIGHT = "#fff4c2"
HIGHLIGHT_BORDER = "#f0ad4e"
SLOW_S = 0.2                    # au-delà, les calculs suivants passent par un fil séparé
SLICE = 25                      # blocs affichés au plus par tranche
SLICE_S = 0.04                  # et durée d'une tranche : la boucle d'événements reprend la main
TABLE_ROWS = 8                  # lignes d'un tableau de section prédéfinie montrées dans l'aperçu
HEADING_SIZES = (15, 13, 12, 11, 10, 10)
PARAGRAPH_TAGS = {"normal": "pbody", "note": "pnote", "alert": "palert", "quote": "pquote", "bullet": "pbullet",
                  "caption": "pcaption", "more": "pmore"}


def _hex(color: str, default: str = DEFAULT_ACCENT) -> str:
    value = (color or "").strip().lstrip("#")
    return f"#{value}" if len(value) == 6 and all(c in "0123456789abcdefABCDEF" for c in value) else default


class PreviewRenderer(RichRenderer):
    """``RichRenderer`` de l'aperçu : contenu riche des éléments avec le magasin d'images du résultat."""

    def rich(self, text, tags=()) -> None:
        blocks = getattr(text, "blocks", None)
        if blocks:
            self.store = getattr(text, "store", None) or self.store
            self.blocks(blocks)
        else:
            self.insert(str(text).rstrip("\n") + "\n", tags)


class ReportPreview(ttk.Frame):
    """Aperçu d'un rapport conçu ; ``on_click(path)`` reçoit le chemin du nœud cliqué."""

    def __init__(self, master, on_click: Callable[[str], None] | None = None) -> None:
        super().__init__(master)
        self.on_click = on_click
        self.text = tk.Text(self, wrap="word", relief="flat", borderwidth=0, padx=10, pady=8, cursor="arrow",
                            background="#ffffff", state="disabled", height=12)
        bar = ttk.Scrollbar(self, orient="vertical")
        link_scroll(self.text, bar)
        bar.pack(side="right", fill="y")
        self.text.pack(fill="both", expand=True)
        self.renderer = PreviewRenderer(self.text)
        self.result = None
        self.spec = None
        self.template = None
        self.accent = DEFAULT_ACCENT
        self.tags: dict[str, str] = {}            # chemin du nœud → marque
        self.tag_paths: dict[str, str] = {}       # marque → chemin
        self.widget_paths: dict[str, str] = {}    # fenêtre incorporée → chemin
        self.highlighted = ""
        self.duration = 0.0
        self.slow = False
        self.worker: TaskWorker | None = None
        self.error = ""
        self._queue: list = []
        self._job: str | None = None
        self._cover_cache: tuple | None = None
        self._configure_tags()
        self.text.bind("<Button-1>", self._on_click)
        self.bind("<Destroy>", self._on_destroy, add="+")

    # ------------------------------------------------------------------ apparence
    def _configure_tags(self, family: str = "", heading_family: str = "", size: int = 0) -> None:
        base = tkfont.nametofont("TkDefaultFont")
        family = family or base.actual("family")
        heading_family = heading_family or family
        size = size or base.actual("size")
        small = max(size - 1, 7)
        t = self.text
        t.configure(font=(family, size))
        for level, hsize in enumerate(HEADING_SIZES, start=1):
            t.tag_configure(f"ph{level}", font=(heading_family, max(hsize, size), "bold"), foreground=self.accent,
                            spacing1=10 if level <= 2 else 6, spacing3=3)
        t.tag_configure("pbody", spacing1=2, spacing3=4)
        t.tag_configure("pnote", background="#e8f1fb", foreground="#1f4e79", lmargin1=8, lmargin2=8,
                        spacing1=3, spacing3=5)
        t.tag_configure("palert", background="#fdecea", foreground="#9c1c1c", lmargin1=8, lmargin2=8,
                        spacing1=3, spacing3=5)
        t.tag_configure("pquote", foreground="#555", lmargin1=24, lmargin2=24, font=(family, size, "italic"))
        t.tag_configure("pbullet", lmargin1=12, lmargin2=24)
        t.tag_configure("pcaption", font=(family, small, "bold"), foreground="#333", spacing1=4)
        t.tag_configure("pmore", foreground="#888", font=(family, small, "italic"), spacing1=2)
        t.tag_configure("pbreak", foreground="#999", justify="center", spacing1=8, spacing3=8)
        t.tag_configure("ptoc_title", font=(heading_family, size + 1, "bold"), foreground=self.accent, spacing1=6)
        t.tag_configure("ptoc", foreground="#333")
        t.tag_configure("pcover_title", font=(heading_family, size + 8, "bold"), foreground=self.accent,
                        spacing1=16, spacing3=8)
        t.tag_configure("pcover", foreground="#444", spacing1=2)
        t.tag_configure("pcover_hint", foreground="#999", font=(family, small, "italic"))
        t.tag_configure("pinfo", foreground="#555", font=(family, size, "italic"), spacing1=12, justify="center")
        t.tag_configure("perror", foreground="#c62828", spacing1=12)
        t.tag_configure("right", justify="right")
        t.tag_configure("center", justify="center")

    def _apply_look(self) -> None:
        """Couleur d'accent et polices : celles du modèle de document, sinon de la mise en page."""
        page = (self.spec.page if self.spec is not None else None) or PageLayout()
        tpl = self.template
        accent = (tpl.accent if tpl is not None else "") or page.accent or DEFAULT_ACCENT
        self.accent = _hex(accent)
        families = set(tkfont.families(self.text))
        body = (tpl.fonts.get("body", "") if tpl is not None else "") or page.font
        heading = (tpl.fonts.get("heading", "") if tpl is not None else "") or body
        size = (tpl.font_size if tpl is not None else 0) or page.font_size
        self._configure_tags(body if body in families else "", heading if heading in families else "",
                             int(round(size)) if size else 0)

    # ------------------------------------------------------------------ données
    def set_result(self, result) -> None:
        self.result = result
        self.slow = False

    def render(self, spec, template=None) -> None:
        """Calcule puis affiche l'aperçu de ``spec`` (et de son modèle de document ``template``)."""
        self.spec, self.template = spec, template
        self.cancel()
        if self.result is None:
            self._clear()
            self._apply_look()
            self.renderer.insert(tr("gui.designer.no_result") + "\n", ("pinfo",))
            return
        if self.slow:
            self.worker = TaskWorker(self._compute, self.result, spec).start()
            self._job = self.after(30, self._poll)
            return
        start = time.perf_counter()
        try:
            blocks = self._compute(self.result, spec)
        except ReqtrackError as exc:
            self._show_error(exc)
            return
        finally:
            self.duration = time.perf_counter() - start
        self.slow = self.duration > SLOW_S
        self._show(blocks)

    @staticmethod
    def _compute(result, spec) -> list:
        return Engine(result, spec, preview_limit=PREVIEW_LIMIT).run()

    def _poll(self) -> None:
        self._job = None
        worker = self.worker
        if worker is None:
            return
        for message in worker.poll():
            if message[0] == "done":
                self.worker = None
                self._show(message[1])
            elif message[0] == "error":
                self.worker = None
                self._show_error(message[1])
        if self.worker is not None:
            self._job = self.after(30, self._poll)

    @property
    def busy(self) -> bool:
        return self.worker is not None or bool(self._queue)

    def wait(self, timeout: float = 30.0) -> None:
        """Attend la fin du calcul en cours puis termine l'affichage (essais, enregistrement des captures)."""
        end = time.monotonic() + timeout
        while self.worker is not None and time.monotonic() < end:
            self.worker.thread.join(0.05)
            self._poll()
        self.finish()

    def cancel(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        self.worker = None
        self._queue = []

    def _on_destroy(self, event) -> None:
        if event.widget is self:
            self.cancel()

    # ------------------------------------------------------------------ affichage
    def _clear(self) -> None:
        self.renderer.clear()
        for tag in self.tag_paths:
            self.text.tag_delete(tag)
        self.tags.clear()
        self.tag_paths.clear()
        self.widget_paths.clear()
        self.error = ""

    def _show_error(self, exc) -> None:
        self._clear()
        self.error = str(exc)
        self.renderer.insert(tr("gui.designer.preview_error", error=exc) + "\n", ("perror",))

    def _show(self, blocks: list) -> None:
        self._clear()
        self._apply_look()
        self.renderer.store = getattr(self.result, "images", None)
        page = self.spec.page or PageLayout()
        if page.cover:
            self._cover()
        self._queue = list(blocks)
        self._job = self.after(1, self._slice)      # calcul et page de garde déjà faits dans ce passage

    def _slice(self) -> None:
        self._job = None
        count, end = 0, time.perf_counter() + SLICE_S
        while self._queue and count < SLICE and (count == 0 or time.perf_counter() < end):
            self._block(self._queue.pop(0))
            count += 1
        if self._queue:
            self._job = self.after(1, self._slice)
        elif self.highlighted:
            self.highlight(self.highlighted, see=False)

    def finish(self) -> None:
        """Affiche aussitôt les blocs restants."""
        if self._job is not None and self.worker is None:
            self.after_cancel(self._job)
            self._job = None
        while self._queue:
            self._block(self._queue.pop(0))
        if self.highlighted:
            self.highlight(self.highlighted, see=False)

    def _tag(self, path: str) -> str:
        tag = self.tags.get(path)
        if tag is None:
            tag = self.tags[path] = f"n{len(self.tags)}"
            self.tag_paths[tag] = path
        return tag

    def _block(self, block) -> None:
        start = self.text.index("end-1c")
        try:
            self._draw(block)
        except tk.TclError:                 # widget détruit pendant un affichage par tranches
            return
        path = getattr(block, "path", "")
        if path:
            self.text.tag_add(self._tag(path), start, "end-1c")

    def _put(self, text: str, *tags) -> None:
        self.renderer.insert(text, tags)

    def _draw(self, block) -> None:
        if isinstance(block, HeadingBlock):
            label = f"{block.number}  {block.text}" if block.number else block.text
            self._put(label + "\n", f"ph{min(max(block.level, 1), 6)}")
        elif isinstance(block, ParagraphBlock):
            tag = PARAGRAPH_TAGS.get(block.style, "pbody")
            text = block.text
            if getattr(text, "blocks", None):
                self.renderer.rich(text)
            else:
                prefix = "• " if block.style == "bullet" else ""
                self._put(prefix + str(text).rstrip("\n") + "\n", tag)
        elif isinstance(block, FieldsBlock):
            rows = [(label, str(value), status) for label, value, status in block.rows]
            self._embed(self._grid(self.text, None, [[r[0], r[1]] for r in rows], [r[2] for r in rows],
                                   label_col=True), block.path)
        elif isinstance(block, TableBlock):
            table = block.table
            if table.title:
                self._put(table.title + "\n", "pcaption")
            if not table.rows:
                self._put((block.empty or "—") + "\n", "pnote")
            else:
                self._embed(self._grid(self.text, table.headers, table.rows, table.row_status), block.path)
        elif isinstance(block, RichBlock):
            self.renderer.rich(block.text, ("pbody",))
        elif isinstance(block, ImageData):
            self._image(block)
        elif isinstance(block, PageBreakBlock):
            self._page_break()
        elif isinstance(block, TocBlock):
            self._put((block.title or tr("report.header.toc")) + "\n", "ptoc_title")
            for entry in block.entries[:30]:
                indent = "    " * (entry.level - 1)
                label = f"{entry.number} {entry.text}" if entry.number else entry.text
                self._put(f"{indent}{label}\n", "ptoc")
            if len(block.entries) > 30:
                self._put(tr("report.designed.more", count=len(block.entries) - 30) + "\n", "pmore")
        elif isinstance(block, ColumnsBlock):
            self._embed(self._columns(block), block.path)
        elif isinstance(block, LayoutBlock):
            if block.break_before:
                self._page_break(tr("gui.designer.landscape_section") if block.landscape else "")
            for inner in block.blocks:
                self._block(inner)
        elif isinstance(block, EmbeddedBlock):
            self._embedded(block)

    def _page_break(self, label: str = "") -> None:
        text = tr("gui.designer.page_break_line") + (f" · {label}" if label else "")
        self._put(f"─────────────  {text}  ─────────────\n", "pbreak")

    # ------------------------------------------------------------------ grilles
    def _grid(self, parent, headers, rows, statuses=None, label_col: bool = False) -> tk.Frame:
        frame = tk.Frame(parent, background=GRID_COLOR, highlightthickness=2, highlightbackground="#ffffff")
        base = tkfont.nametofont("TkDefaultFont")
        family, size = base.actual("family"), max(base.actual("size") - 1, 7)
        n_cols = max(len(headers or ()), max((len(r) for r in rows), default=1), 1)
        page = self.renderer.page_width() if parent is self.text else 260
        wrap = max(int(page / n_cols) - 16, 60)
        if label_col and n_cols == 2:
            widths = [min(140, wrap), max(page - 170, 100)]
        else:
            widths = [wrap] * n_cols
        r0 = 0
        if headers:
            for c, text in enumerate(headers):
                tk.Label(frame, text=text, background=self.accent, foreground="#ffffff", anchor="w", justify="left",
                         padx=4, font=(family, size, "bold"), wraplength=widths[c]).grid(
                    row=0, column=c, sticky="nsew", padx=(0, 1), pady=(0, 1))
            r0 = 1
        for r, row in enumerate(rows, start=r0):
            status = (statuses[r - r0] if statuses and r - r0 < len(statuses) else None)
            bg = STATUS_BG.get(status, "#ffffff")
            for c in range(n_cols):
                text = str(row[c]) if c < len(row) else ""
                first = label_col and c == 0
                tk.Label(frame, text=text, anchor="nw", justify="left", padx=4,
                         background="#eef1f5" if first else (bg if (not label_col or c == 1) else "#ffffff"),
                         font=(family, size, "bold") if first else (family, size),
                         wraplength=widths[c]).grid(row=r, column=c, sticky="nsew", padx=(0, 1), pady=(0, 1))
        return frame

    def _embed(self, widget: tk.Widget, path: str) -> None:
        self.renderer._embed(widget, _plain(widget))
        if path:
            self.widget_paths[str(widget)] = path
            _bind_tree(widget, lambda _e, p=path: self._clicked(p))

    def _columns(self, block: ColumnsBlock) -> tk.Frame:
        frame = tk.Frame(self.text, background="#ffffff", highlightthickness=2, highlightbackground="#ffffff")
        total = sum(w or 0 for w, _ in block.columns) or len(block.columns) or 1
        page = self.renderer.page_width()
        for c, (width, inner) in enumerate(block.columns):
            share = (width or (total / max(len(block.columns), 1))) / total
            col = tk.Frame(frame, background="#ffffff", width=int(page * share))
            col.grid(row=0, column=c, sticky="nw", padx=(0, 8))
            for sub in inner:
                self._mini(col, sub, max(int(page * share) - 12, 80))
        return frame

    def _mini(self, parent, block, wrap: int) -> None:
        """Bloc simplifié dans une colonne : titres, paragraphes, fiches, tableaux et sous-blocs."""
        base = tkfont.nametofont("TkDefaultFont")
        family, size = base.actual("family"), base.actual("size")
        if isinstance(block, HeadingBlock):
            label = f"{block.number}  {block.text}" if block.number else block.text
            tk.Label(parent, text=label, font=(family, size + 1, "bold"), foreground=self.accent, background="#ffffff",
                     anchor="w", justify="left", wraplength=wrap).pack(anchor="w", fill="x")
        elif isinstance(block, (ParagraphBlock, RichBlock)):
            tk.Label(parent, text=str(block.text), background="#ffffff", anchor="w", justify="left",
                     wraplength=wrap).pack(anchor="w", fill="x")
        elif isinstance(block, FieldsBlock):
            self._grid(parent, None, [[a, str(b)] for a, b, _s in block.rows], [s for _a, _b, s in block.rows],
                       label_col=True).pack(anchor="w", pady=2)
        elif isinstance(block, TableBlock) and block.table.rows:
            self._grid(parent, block.table.headers, block.table.rows, block.table.row_status).pack(anchor="w", pady=2)
        elif isinstance(block, (LayoutBlock, ColumnsBlock)):
            inner = block.blocks if isinstance(block, LayoutBlock) else [b for _w, bs in block.columns for b in bs]
            for sub in inner:
                self._mini(parent, sub, wrap)

    # ------------------------------------------------------------------ sections prédéfinies, images
    def _embedded(self, block: EmbeddedBlock) -> None:
        section = block.section
        for paragraph in section.paragraphs:
            self._put(str(paragraph) + "\n", "pbody")
        if section.figure:
            self._put(tr("gui.designer.figure") + "\n", "pmore")
        for table in section.tables:
            if table.title:
                self._put(table.title + "\n", "pcaption")
            rows = table.rows[:TABLE_ROWS]
            if rows:
                self._embed(self._grid(self.text, table.headers, rows, table.row_status[:TABLE_ROWS]), block.path)
            if len(table.rows) > TABLE_ROWS:
                self._put(tr("report.designed.more", count=len(table.rows) - TABLE_ROWS) + "\n", "pmore")
        shown = 0
        for item in section.flow:
            if shown >= TABLE_ROWS * 2:
                self._put(tr("report.designed.more", count=len(section.flow) - shown) + "\n", "pmore")
                break
            shown += 1
            if isinstance(item, FlowHeading):
                self._put(item.text + "\n", f"ph{min(block.level + item.level, 6)}")
            elif isinstance(item, FlowElement):
                self._put(f"{item.element_id} {item.title}\n", "pcaption")

    def _image(self, block: ImageData) -> None:
        photo = None
        try:
            pil_image = require("PIL.Image", "Pillow")
            pil_tk = require("PIL.ImageTk", "Pillow")
            image = pil_image.open(io.BytesIO(block.data))
            image.load()
            image.thumbnail((self.renderer.page_width(), 300))
            photo = pil_tk.PhotoImage(image, master=self.text)
        except Exception as exc:            # Pillow absent ou image illisible : son nom à la place
            logger.info("image %s non affichée dans l'aperçu : %s", block.name, exc)
        if photo is None:
            self._put(tr("report.designed.image", name=block.name) + "\n", "pmore")
        else:
            self.renderer.photos.append(photo)
            self.renderer._writable()
            name = self.text.image_create("end", image=photo, padx=2, pady=4)
            self.text.insert("end", "\n")
            self.renderer._readonly()
            self.renderer.embedded_text[str(name)] = tr("report.designed.image", name=block.name)
        if block.caption:
            self._put(block.caption + "\n", "pcaption")

    # ------------------------------------------------------------------ page de garde
    def _cover(self) -> None:
        start = self.text.index("end-1c")
        if self.template is not None and self.template.cover_size:
            self._template_cover()
        else:
            spec = self.spec
            project = self.result.project
            self._put(tr("gui.designer.cover") + "\n", "pcover_hint")
            self._put(report_title(spec) + "\n", "pcover_title")
            if spec.author:
                self._put(spec.author + "\n", "pcover")
            version = f" — version {project.version}" if project.version else ""
            self._put(f"{project.name}{version}\n", "pcover")
            self._put(global_values(self.result, spec, _now())["date"] + "\n", "pcover")
        self._page_break()
        self.text.tag_add(self._tag(""), start, "end-1c")

    def _template_cover(self) -> None:
        from ..reports.doc_template import cover_image, cover_rows
        tpl = self.template
        values = global_values(self.result, self.spec, _now())
        key = (str(tpl.path), id(tpl), tuple(sorted(values.items())))
        if self._cover_cache is None or self._cover_cache[0] != key:
            try:
                rows, logo = cover_rows(tpl, values), cover_image(tpl)
            except Exception as exc:          # modèle illisible : l'aperçu continue sans sa page de garde
                logger.info("page de garde du modèle non lue : %s", exc)
                rows, logo = [], None
            self._cover_cache = (key, rows, logo)
        _key, rows, logo = self._cover_cache
        self._put(tr("gui.designer.cover_template", name=tpl.path.name) + "\n", "pcover_hint")
        if logo:
            self._logo(logo)
        base = tkfont.nametofont("TkDefaultFont")
        families = set(tkfont.families(self.text))
        family = tpl.fonts.get("body", "")
        family = family if family in families else base.actual("family")
        table: list = []
        for row in rows + [[]]:
            if len(row) > 1:
                table.append([c.text for c in row])
                continue
            if table:
                self._embed(self._grid(self.text, None, table, label_col=len(table[0]) == 2), "")
                table = []
            if not row:
                continue
            cell = row[0]
            name = f"cover{len(self.tags)}_{abs(hash((cell.bold, cell.italic, cell.size, cell.color)))}"
            weight = "bold" if cell.bold else "normal"
            slant = "italic" if cell.italic else "roman"
            size = int(round(cell.size)) if cell.size else base.actual("size")
            self.text.tag_configure(name, font=(family, min(max(size, 7), 28), weight, slant),
                                    foreground=_hex(cell.color, "#222222"), spacing1=4, spacing3=2)
            self._put(cell.text + "\n", name)

    def _logo(self, data: bytes) -> None:
        try:
            pil_image = require("PIL.Image", "Pillow")
            pil_tk = require("PIL.ImageTk", "Pillow")
            image = pil_image.open(io.BytesIO(data))
            image.load()
            image.thumbnail((240, 60))
            photo = pil_tk.PhotoImage(image, master=self.text)
        except Exception as exc:              # logo illisible : simplement omis
            logger.info("logo du modèle non affiché : %s", exc)
            return
        self.renderer.photos.append(photo)
        self.renderer._writable()
        start = self.text.index("end-1c")
        name = self.text.image_create("end", image=photo)
        self.text.insert("end", "\n")
        self.text.tag_add("right", start, "end-1c")
        self.renderer._readonly()
        self.renderer.embedded_text[str(name)] = tr("template.logo").strip(" ·")

    # ------------------------------------------------------------------ navigation
    def path_at(self, index: str) -> str | None:
        """Chemin du nœud qui a produit le texte à ``index`` (le plus profond), None hors d'un bloc."""
        paths = [self.tag_paths[t] for t in self.text.tag_names(index) if t in self.tag_paths]
        if not paths:
            return None
        return max(paths, key=len)

    def _on_click(self, event) -> None:
        index = self.text.index(f"@{event.x},{event.y}")
        path = self.path_at(index)
        if path is not None:
            self._clicked(path)

    def _clicked(self, path: str) -> None:
        if self.on_click is not None:
            self.on_click(path)

    def highlight(self, path: str | None, see: bool = True) -> None:
        """Surligne ce qu'a produit le nœud ``path`` et ses descendants ; ``None`` ou "" : rien."""
        self.highlighted = path or ""
        for tag in self.tag_paths:
            self.text.tag_configure(tag, background="")
        for widget in self.renderer.windows:
            try:
                widget.configure(highlightbackground="#ffffff")
            except tk.TclError:
                pass
        if not path:
            return
        first = None
        for p, tag in self.tags.items():
            if p == path or p.startswith(path + "."):
                self.text.tag_configure(tag, background=HIGHLIGHT)
                self.text.tag_raise(tag)
                ranges = self.text.tag_ranges(tag)
                if ranges and (first is None or self.text.compare(ranges[0], "<", first)):
                    first = str(ranges[0])
        for widget in self.renderer.windows:
            p = self.widget_paths.get(str(widget), "")
            if p and (p == path or p.startswith(path + ".")):
                try:
                    widget.configure(highlightbackground=HIGHLIGHT_BORDER)
                except tk.TclError:
                    pass
        if see and first is not None:
            self.text.see(first)

    def plain_text(self) -> str:
        return self.renderer.plain_text()


def _now():
    from datetime import datetime
    return datetime.now()


def _plain(widget: tk.Widget) -> str:
    """Texte d'une fenêtre incorporée : grille de cellules (tabulations, sauts de ligne), sinon ses libellés."""
    rows = _rows(widget)
    if rows:
        return "\n".join("\t".join(str(w.cget("text")) for w in row) for row in rows)
    out = []
    for child in widget.winfo_children():
        out.append(str(child.cget("text")) if isinstance(child, tk.Label) else _plain(child))
    return "\n".join(o for o in out if o)


def _rows(frame: tk.Frame) -> list[list[tk.Widget]]:
    """Cellules d'une grille, rangées par ligne (relecture du texte affiché)."""
    cells: dict[int, list] = {}
    for child in frame.grid_slaves():
        info = child.grid_info()
        cells.setdefault(int(info["row"]), []).append((int(info["column"]), child))
    return [[w for _c, w in sorted(cells[r], key=lambda x: x[0])] for r in sorted(cells)
            if all(isinstance(w, tk.Label) for _c, w in cells[r])]


def _bind_tree(widget: tk.Widget, func) -> None:
    widget.bind("<Button-1>", func, add="+")
    for child in widget.winfo_children():
        _bind_tree(child, func)
