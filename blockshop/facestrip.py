"""The row of six little faces under the canvas - preview and selector in one.

Clicking a face links or unlinks it. Every linked face gets whatever you paint,
which is how one drawing covers the four sides of a grass-style block.
"""

from __future__ import annotations

import tkinter as tk

from . import theme
from .model import FACE_LABEL, GRID, STRIP_ORDER


class FaceStrip(tk.Frame):
    def __init__(self, master, cell=5, on_click=None):
        super().__init__(master, bg=theme.PANEL, highlightthickness=1,
                         highlightbackground=theme.PANEL_EDGE)
        self.cell = cell
        self.on_click = on_click
        self._pixel_ids = {}
        self._wrappers = {}
        self._labels = {}
        self._tags = {}

        header = tk.Frame(self, bg=theme.PANEL)
        header.pack(fill="x", padx=10, pady=(7, 0))
        theme.heading(header, "All six sides").pack(side="left")
        tk.Label(
            header,
            text="click a side to link it · everything you paint goes to every linked side",
            font=theme.F_SMALL, bg=theme.PANEL, fg=theme.INK_SOFT,
        ).pack(side="left", padx=8)

        row = tk.Frame(self, bg=theme.PANEL)
        row.pack(padx=10, pady=8)

        size = GRID * cell
        for key in STRIP_ORDER:
            column = tk.Frame(row, bg=theme.PANEL)
            column.pack(side="left", padx=7)

            wrapper = tk.Frame(column, bg=theme.PANEL_EDGE, padx=3, pady=3)
            wrapper.pack()
            self._wrappers[key] = wrapper

            canvas = tk.Canvas(wrapper, width=size, height=size,
                               highlightthickness=0, bg=theme.CHECKER_A,
                               cursor="hand2")
            canvas.pack()
            for y in range(GRID):
                for x in range(GRID):
                    if (x + y) % 2:
                        canvas.create_rectangle(
                            x * cell, y * cell, (x + 1) * cell, (y + 1) * cell,
                            fill=theme.CHECKER_B, outline="",
                        )
            ids = []
            for y in range(GRID):
                for x in range(GRID):
                    ids.append(canvas.create_rectangle(
                        x * cell, y * cell, (x + 1) * cell, (y + 1) * cell,
                        fill="", outline="",
                    ))
            self._pixel_ids[key] = (canvas, ids)

            label = tk.Label(column, text=FACE_LABEL[key], font=theme.F_SMALL,
                             bg=theme.PANEL, fg=theme.INK)
            label.pack(pady=(3, 0))
            self._labels[key] = label

            tag = tk.Label(column, text=" ", font=(theme.FONT, 8, "bold"),
                           bg=theme.PANEL, fg=theme.SELECT)
            tag.pack()
            self._tags[key] = tag

            for widget in (canvas, label):
                widget.bind("<Button-1>", lambda _e, k=key: self._clicked(k))

    def _clicked(self, key):
        if self.on_click:
            self.on_click(key)

    def bind_face(self, key, sequence, handler):
        """Let the app add its own click handling, e.g. right-click to link."""
        canvas, _ids = self._pixel_ids[key]
        canvas.bind(sequence, handler)
        self._labels[key].bind(sequence, handler)

    # -- drawing ----------------------------------------------------------
    def set_pixel(self, key, x, y, color):
        canvas, ids = self._pixel_ids[key]
        canvas.itemconfig(ids[y * GRID + x], fill=color or "")

    def refresh_face(self, key, face):
        canvas, ids = self._pixel_ids[key]
        for index, color in enumerate(face.pixels):
            canvas.itemconfig(ids[index], fill=color or "")

    def refresh_all(self, block):
        for key in STRIP_ORDER:
            self.refresh_face(key, block.face(key))

    def set_selection(self, selected, primary):
        for key in STRIP_ORDER:
            if key == primary:
                edge, tag, color = theme.PRIMARY_RING, "painting", theme.ACCENT
            elif key in selected:
                edge, tag, color = theme.SELECT, "linked", theme.SELECT
            else:
                edge, tag, color = theme.PANEL_EDGE, " ", theme.INK_SOFT
            self._wrappers[key].config(bg=edge)
            self._tags[key].config(text=tag, fg=color)
            self._labels[key].config(
                font=(theme.FONT, 9, "bold") if key == primary else theme.F_SMALL
            )
