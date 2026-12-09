"""The row of six little sides - preview and selector in one.

Clicking a side paints it; right-clicking links it. Everything you paint
lands on every linked side, which is how one drawing covers the four sides
of a grass-style block.
"""

from __future__ import annotations

import tkinter as tk

from . import theme
from .model import FACE_LABEL, GRID, STRIP_ORDER

CELL = 4
PAD = 6


class FaceStrip(tk.Frame):
    def __init__(self, master, cell=CELL, on_click=None):
        super().__init__(master, bg=theme.PANEL, highlightthickness=1,
                         highlightbackground=theme.PANEL_EDGE)
        self.cell = cell
        self.on_click = on_click
        self._pixel_ids = {}
        self._frames = {}
        self._labels = {}
        self._tags = {}

        header = tk.Frame(self, bg=theme.PANEL)
        header.pack(fill="x", padx=theme.scaled(16), pady=(theme.scaled(10), 0))
        theme.heading(header, "ALL SIX SIDES").pack(side="left")
        tk.Label(
            header,
            text="click a side to paint it  ·  right-click to link it  ·  "
                 "everything you paint goes to every linked side",
            font=theme.F_SMALL, bg=theme.PANEL, fg=theme.INK_SOFT,
        ).pack(side="left", padx=theme.scaled(10))

        row = tk.Frame(self, bg=theme.PANEL)
        row.pack(padx=theme.scaled(16), pady=(theme.scaled(8), theme.scaled(10)))

        art = GRID * cell
        box = art + theme.scaled(PAD) * 2

        for key in STRIP_ORDER:
            column = tk.Frame(row, bg=theme.PANEL)
            column.pack(side="left", padx=theme.scaled(8))

            canvas = tk.Canvas(column, width=box, height=box, bg=theme.PANEL,
                               highlightthickness=0, cursor="hand2")
            canvas.pack()

            frame = theme.round_rect(canvas, 1, 1, box - 1, box - 1, radius=10,
                                     fill=theme.PAPER, outline=theme.PANEL_EDGE,
                                     width=2)
            self._frames[key] = (canvas, frame)

            ids = []
            for y in range(GRID):
                for x in range(GRID):
                    shade = theme.CHECKER_A if (x + y) % 2 == 0 else theme.CHECKER_B
                    ids.append(canvas.create_rectangle(
                        PAD + x * cell, PAD + y * cell,
                        PAD + (x + 1) * cell, PAD + (y + 1) * cell,
                        fill=shade, outline="",
                    ))
            self._pixel_ids[key] = (canvas, ids)

            label = tk.Label(column, text=FACE_LABEL[key], font=theme.F_SMALL,
                             bg=theme.PANEL, fg=theme.INK_SOFT)
            label.pack(pady=(theme.scaled(4), 0))
            self._labels[key] = label

            tag = tk.Label(column, text=" ", font=theme.F_TINY,
                           bg=theme.PANEL, fg=theme.SELECT)
            tag.pack()
            self._tags[key] = tag

            for widget in (canvas, label):
                widget.bind("<Button-1>", lambda _e, k=key: self._clicked(k))

    def _clicked(self, key):
        if self.on_click:
            self.on_click(key)

    def bind_face(self, key, sequence, handler):
        """Let the app add its own handling, such as right-click to link."""
        canvas, _ids = self._pixel_ids[key]
        canvas.bind(sequence, handler)
        self._labels[key].bind(sequence, handler)

    # -- drawing ----------------------------------------------------------
    def set_pixel(self, key, x, y, color):
        canvas, ids = self._pixel_ids[key]
        shade = theme.CHECKER_A if (x + y) % 2 == 0 else theme.CHECKER_B
        canvas.itemconfig(ids[y * GRID + x], fill=color or shade)

    def refresh_face(self, key, face):
        canvas, ids = self._pixel_ids[key]
        for index, color in enumerate(face.pixels):
            if color is None:
                x, y = index % GRID, index // GRID
                color = theme.CHECKER_A if (x + y) % 2 == 0 else theme.CHECKER_B
            canvas.itemconfig(ids[index], fill=color)

    def refresh_all(self, block):
        for key in STRIP_ORDER:
            self.refresh_face(key, block.face(key))

    def set_selection(self, selected, primary):
        for key in STRIP_ORDER:
            canvas, frame = self._frames[key]
            if key == primary:
                edge, tag, colour, width = theme.INK, "painting", theme.INK, 3
            elif key in selected:
                edge, tag, colour, width = theme.SELECT, "linked", theme.SELECT, 3
            else:
                edge, tag, colour, width = theme.PANEL_EDGE, " ", theme.INK_SOFT, 2
            canvas.itemconfig(frame, outline=edge, width=width)
            self._tags[key].config(text=tag, fg=colour)
            self._labels[key].config(
                fg=theme.INK if key == primary else theme.INK_SOFT,
                font=(theme.FONT, 9, "bold") if key == primary else theme.F_SMALL,
            )
