"""Rendu du contenu riche dans un ``tk.Text`` (SDD_REQTRACK_FR_0720_a).

``RichRenderer`` insère titres, en-têtes d'élément, texte, tableaux (grille de cellules dans un
``Frame`` incorporé) et images (``PhotoImage`` de Tk pour PNG et GIF, Pillow pour les autres
formats, réduites à la largeur de la page), dans l'ordre du document ; une image en ligne reste
dans sa ligne de texte. Un format non affichable est remplacé par un cadre portant son nom et son
format. Le widget est laissé en lecture seule entre deux insertions.
"""
from __future__ import annotations

import base64
import io
import math
import tkinter as tk
from tkinter import font as tkfont

from ..compat import require
from ..errors import MissingDependencyError
from ..core.richtext import ImageBlock, TableBlock, TextBlock, cell_blocks, image_label, unavailable_label
from ..log import logger

HEADING_SIZES = (16, 14, 13, 12, 11, 10)
GRID_COLOR = "#c9ced6"
HEADER_BG = "#eef1f5"
CELL_BG = "#ffffff"
DEFAULT_WIDTH = 640
TK_FORMATS = ("image/png", "image/gif")


class RichRenderer:
    """Insertion de contenu riche à la fin d'un ``tk.Text`` ; les images et cadres créés sont
    conservés (une ``PhotoImage`` sans référence Python disparaît de l'écran)."""

    def __init__(self, text: tk.Text, store=None, wide_cell_images: bool = False) -> None:
        self.text = text
        self.store = store
        # page large (onglet Document) : une image de cellule peut occuper la moitié de la page ;
        # sinon (détail d'un élément, volet étroit) elle reste à la largeur de sa colonne
        self.wide_cell_images = wide_cell_images
        self.photos: list = []
        self.windows: list[tk.Widget] = []
        self.embedded_text: dict[str, str] = {}      # fenêtre ou image incorporée → texte relu
        self.images_shown = 0
        self.placeholders = 0
        base = tkfont.nametofont("TkDefaultFont")
        family = base.actual("family")
        for level, size in enumerate(HEADING_SIZES, start=1):
            text.tag_configure(f"heading{level}", font=(family, size, "bold"), foreground="#1f3864",
                               spacing1=10 if level <= 2 else 6, spacing3=4)
        text.tag_configure("element_id", font=(family, base.actual("size"), "bold"), spacing1=6)
        text.tag_configure("element_title", font=(family, base.actual("size"), "bold"))
        text.tag_configure("detail", foreground="#555", font=(family, max(base.actual("size") - 1, 7)))
        text.tag_configure("selected", background="#fff4c2")
        text.tag_configure("missing_image", foreground="#555", font=(family, base.actual("size"), "italic"))

    # ------------------------------------------------------------------ cycle de vie
    def clear(self) -> None:
        self._writable()
        self.text.delete("1.0", "end")
        # les marques survivent à la suppression du texte : celles de l'affichage précédent sont retirées
        stale = [m for m in self.text.mark_names() if m not in ("insert", "current")]
        if stale:
            self.text.mark_unset(*stale)
        for widget in self.windows:
            try:
                widget.destroy()
            except tk.TclError:
                pass
        self.windows.clear()
        self.embedded_text.clear()
        self.photos.clear()
        self.images_shown = self.placeholders = 0
        self._readonly()

    def _writable(self) -> None:
        self.text.configure(state="normal")

    def _readonly(self) -> None:
        self.text.configure(state="disabled")

    def page_width(self) -> int:
        width = self.text.winfo_width()
        if width <= 50:                   # onglet tout juste montré : géométrie en attente de calcul
            self.text.update_idletasks()
            width = self.text.winfo_width()
        return max((width if width > 50 else DEFAULT_WIDTH) - 40, 120)

    # ------------------------------------------------------------------ insertion
    def insert(self, text: str, tags=()) -> None:
        self._writable()
        self.text.insert("end", text, tags)
        self._readonly()

    def mark(self, name: str) -> None:
        self.text.mark_set(name, "end-1c")
        self.text.mark_gravity(name, "left")

    def heading(self, level: int, label: str, mark: str | None = None) -> None:
        if mark:
            self.mark(mark)
        self.insert(label + "\n", (f"heading{min(max(level, 1), len(HEADING_SIZES))}",))

    def element_header(self, ident: str, title: str, mark: str | None = None) -> None:
        if mark:
            self.mark(mark)
        self.insert(ident, ("element_id",))
        self.insert((" " + title if title else "") + "\n", ("element_title",))

    def element(self, ident: str, title: str, blocks, mark: str | None = None) -> None:
        """Un élément comme dans son document : si son texte commence par la ligne qui porte son
        identifiant, cette ligne est mise en gras ; sinon (élément d'une ligne de tableau, d'un titre…)
        l'identifiant et le titre la précèdent en gras."""
        blocks = list(blocks)
        first = blocks[0] if blocks and isinstance(blocks[0], TextBlock) else None
        line, sep, rest = first.text.partition("\n") if first is not None else ("", "", "")
        if first is None or ident not in line:
            self.element_header(ident, title, mark)
            self.blocks(blocks)
            return
        if mark:
            self.mark(mark)
        cut = len(line) + len(sep)
        head = [i for i in first.images if i.offset <= len(line)]
        if head:                        # image en ligne dans la ligne de l'identifiant
            self.text_block(TextBlock(line, tuple(head)), ("element_id",))
        else:
            self.insert(line.strip() + "\n", ("element_id",))
        tail = tuple(i.shifted(-cut) for i in first.images if i.offset > len(line))
        if rest.strip("\n") or tail:
            blocks[0] = TextBlock(rest, tail)
        else:
            blocks.pop(0)
        self.blocks(blocks)

    def blocks(self, blocks) -> None:
        for block in blocks:
            if isinstance(block, TextBlock):
                self.text_block(block)
            elif isinstance(block, TableBlock):
                self.table(block.table)
            elif isinstance(block, ImageBlock):
                self.image(block.image)

    def text_block(self, block: TextBlock, tags=()) -> None:
        """Texte d'un bloc, ses images en ligne insérées entre ses morceaux, puis fin de ligne."""
        runs = block.runs()
        if runs and isinstance(runs[-1], str):
            runs[-1] = runs[-1].rstrip("\n")
        for run in runs:
            if isinstance(run, str):
                if run:
                    self.insert(run, tags)
            else:
                self.inline_image(run)
        self.insert("\n", tags)

    def inline_image(self, ref) -> None:
        """Image en ligne, à la suite du texte de sa ligne ; non affichable, son libellé en italique."""
        photo = self.photo(ref, self.page_width())
        if photo is None:
            self.placeholders += 1
            self.insert(unavailable_label(ref), ("missing_image",))
            return
        self.photos.append(photo)
        self.images_shown += 1
        self._writable()
        name = self.text.image_create("end", image=photo, align="center", padx=1)
        self._readonly()
        self.embedded_text[str(name)] = image_label(ref)

    def _embed(self, widget: tk.Widget, plain: str = "") -> None:
        self._writable()
        self.text.window_create("end", window=widget, padx=2, pady=4)
        self.text.insert("end", "\n")
        self._readonly()
        self.windows.append(widget)
        self.embedded_text[str(widget)] = plain

    def plain_text(self) -> str:
        """Texte affiché, tableaux et images incorporés compris (cellules séparées par des
        tabulations, lignes par des sauts de ligne, image par son libellé) : relecture des essais."""
        out: list[str] = []
        for key, value, _index in self.text.dump("1.0", "end-1c", text=True, window=True, image=True):
            out.append(value if key == "text" else self.embedded_text.get(str(value), ""))
        return "".join(out)

    # ------------------------------------------------------------------ tableaux
    def table(self, table) -> tk.Frame:
        frame = tk.Frame(self.text, background=GRID_COLOR, borderwidth=0)
        cols = table.grid_columns()
        n_cols = max(table.columns, 1)
        page = self.page_width()
        wrap = max(int(page / n_cols) - 12, 60)
        widths = [wrap] * n_cols                  # largeur de retour à la ligne de chaque colonne
        image_cols = {c for row, positions in zip(table.rows, cols)
                      for cell, c in zip(row, positions) if cell.images}
        if self.wide_cell_images and image_cols and len(image_cols) < n_cols:
            # page large : les colonnes à images se partagent la moitié de la page, les autres le reste,
            # de sorte que le tableau tienne dans la page
            wide = max(int(page / 2 / len(image_cols)) - 12, wrap)
            narrow = max(int((page - (wide + 12) * len(image_cols)) / (n_cols - len(image_cols))) - 12, 60)
            widths = [wide if c in image_cols else narrow for c in range(n_cols)]
        base = tkfont.nametofont("TkDefaultFont")
        bold = (base.actual("family"), base.actual("size"), "bold")
        plain_rows: list[str] = []
        for r, (row, positions) in enumerate(zip(table.rows, cols)):
            header = r < table.header_rows
            plain_cells: list[str] = []
            for cell, col in zip(row, positions):
                box = tk.Frame(frame, background=HEADER_BG if header else CELL_BG)
                box.grid(row=r, column=col, rowspan=max(cell.rowspan, 1), columnspan=max(cell.colspan, 1),
                         sticky="nsew", padx=(0, 1), pady=(0, 1))
                words = self._cell(box, cell, widths[min(col, n_cols - 1)], bold if header else base)
                plain_cells.append(" ".join(words))
            plain_rows.append("\t".join(plain_cells))
        frame.grid_columnconfigure(tuple(range(n_cols)), weight=1)
        self._embed(frame, "\n".join(plain_rows))
        return frame

    def _cell(self, box: tk.Frame, cell, width: int, font) -> list[str]:
        """Contenu d'une cellule empilé dans son ordre (``cell_blocks``) : texte, image seule sur sa
        ligne, ligne de texte à images en ligne (morceaux côte à côte). Retourne les mots relus."""
        bg = box.cget("background")
        words: list[str] = []
        measure = (font if isinstance(font, tkfont.Font) else tkfont.Font(root=box, font=font)).measure

        def text_label(parent, text: str, wrap: int, side=None):
            label = tk.Label(parent, text=text, justify="left", anchor="nw", wraplength=wrap,
                             background=bg, font=font)
            if side:
                label.pack(side=side, anchor="w")
            else:
                label.pack(fill="both", expand=True, padx=4, pady=2)
            return label

        blocks = cell_blocks(cell)
        if not blocks:
            text_label(box, cell.text, width)
        for block in blocks:
            if isinstance(block, ImageBlock):
                label = self._image_label(box, block.image, width)
                label.pack(anchor="w", padx=4, pady=2)
                words.append(image_label(block.image) if label.cget("image") else unavailable_label(block.image))
                continue
            if not block.images:
                text_label(box, block.text.strip("\n"), width)
                words.append(" ".join(block.text.split()))
                continue
            # lignes du bloc : lignes de texte seules regroupées, ligne à images en ligne côte à côte
            pending: list[str] = []

            def flush() -> None:
                if pending and "".join(pending).strip():
                    text_label(box, "\n".join(pending).strip("\n"), width)
                    words.append(" ".join(" ".join(pending).split()))
                pending.clear()

            line_start = 0
            for line in block.text.split("\n"):
                line_end = line_start + len(line)
                own = tuple(i.shifted(-line_start) for i in block.images if line_start <= i.offset <= line_end)
                line_start = line_end + 1
                if not own:
                    pending.append(line)
                    continue
                flush()
                row = tk.Frame(box, background=bg)
                row.pack(fill="x", anchor="w", padx=4, pady=2)
                remaining = width                 # largeur laissée par les morceaux qui précèdent
                for run in TextBlock(line, own).runs():
                    if isinstance(run, str):
                        longest = max((measure(w) for w in run.split()), default=0)
                        text_label(row, run, max(remaining, longest + 4, 40), side="left")
                        remaining -= min(measure(run), remaining)
                        words.append(" ".join(run.split()))
                    else:
                        label = self._image_label(row, run, width)
                        label.pack(side="left", anchor="w")
                        remaining -= label.winfo_reqwidth()
                        words.append(image_label(run) if label.cget("image") else unavailable_label(run))
            flush()
        return [w for w in words if w]

    # ------------------------------------------------------------------ images
    def photo(self, ref, max_width: int):
        """``PhotoImage`` réduite à ``max_width`` pixels, ou None si l'image n'est pas affichable."""
        data = self.store.data(ref) if self.store is not None else None
        if not data or not ref.displayable:
            return None
        try:
            tk_format = ref.content_type.lower() in TK_FORMATS
            if tk_format and 0 < ref.width <= max_width:          # affichée telle quelle par Tk
                return tk.PhotoImage(master=self.text, data=base64.b64encode(data).decode("ascii"))
            try:
                pil_image = require("PIL.Image", "Pillow")
                pil_tk = require("PIL.ImageTk", "Pillow")
            except MissingDependencyError:
                if not tk_format:
                    raise
                # sans Pillow : réduction de Tk par un facteur entier
                photo = tk.PhotoImage(master=self.text, data=base64.b64encode(data).decode("ascii"))
                factor = math.ceil(photo.width() / max_width) if photo.width() > max_width else 1
                return photo.subsample(factor) if factor > 1 else photo
            image = pil_image.open(io.BytesIO(data))
            image.load()
            if image.width > max_width:                           # réduction lissée, lisible
                size = (max_width, max(int(image.height * max_width / image.width), 1))
                image = image.resize(size, pil_image.LANCZOS)
            return pil_tk.PhotoImage(image, master=self.text)
        except Exception as exc:            # image illisible ou Pillow absent : cadre de remplacement
            logger.info("image %s non affichée : %s", ref.label, exc)
            return None

    def _image_label(self, parent, ref, max_width: int) -> tk.Label:
        photo = self.photo(ref, max_width)
        if photo is not None:
            self.photos.append(photo)
            self.images_shown += 1
            return tk.Label(parent, image=photo, background=parent.cget("background"), borderwidth=0)
        self.placeholders += 1
        return tk.Label(parent, text=unavailable_label(ref), relief="ridge", borderwidth=2, padx=8, pady=6,
                        foreground="#555", background="#f7f7f7")

    def image(self, ref) -> None:
        photo = self.photo(ref, self.page_width())
        if photo is not None:
            self.photos.append(photo)
            self.images_shown += 1
            self._writable()
            name = self.text.image_create("end", image=photo, padx=2, pady=4)
            self.text.insert("end", "\n")
            self._readonly()
            self.embedded_text[str(name)] = image_label(ref)
            return
        self._embed(self._image_label(self.text, ref, self.page_width()), unavailable_label(ref))
