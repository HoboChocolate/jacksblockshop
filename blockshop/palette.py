"""Colour swatches, the current colour, and the last few colours used."""

from __future__ import annotations

import tkinter as tk
from tkinter import colorchooser

from . import theme

# Minecraft's sixteen dyes first, then handy natural tones.
SWATCHES = [
    "#f9fffe", "#9d9d97", "#474f52", "#1d1d21",
    "#835432", "#b02e26", "#f9801d", "#fed83d",
    "#80c71f", "#5e7c16", "#169c9c", "#3ab3da",
    "#3c44aa", "#8932b8", "#c74ebd", "#f38baa",
    "#7f7f7f", "#5d9c3c", "#dbd3a0", "#9c7f4e",
    "#4a7a2a", "#3f76e4", "#ff6d00", "#d8d8d8",
    "#c9a227", "#6b4630", "#41281a", "#2b1810",
    "#ffffff", "#343434", "#8a5c3e", "#2d7f4f",
]
COLUMNS = 8
SWATCH = 28
GAP = 3
RECENT_SLOTS = 8


class PaletteBar(tk.Frame):
    def __init__(self, master, on_pick=None):
        super().__init__(master, bg=theme.PANEL)
        self.on_pick = on_pick
        self.color = "#c9a227"
        self.recent = []

        theme.heading(self, "COLOURS").pack(fill="x", padx=14, pady=(12, 5))

        rows = (len(SWATCHES) + COLUMNS - 1) // COLUMNS
        width = COLUMNS * SWATCH + (COLUMNS - 1) * GAP
        height = rows * SWATCH + (rows - 1) * GAP
        self.grid_canvas = tk.Canvas(self, width=width, height=height,
                                     bg=theme.PANEL, highlightthickness=0,
                                     cursor="hand2")
        self.grid_canvas.pack(padx=14)

        self._swatch_ids = []
        self._ring_ids = []
        for index, color in enumerate(SWATCHES):
            col, row = index % COLUMNS, index // COLUMNS
            x = col * (SWATCH + GAP)
            y = row * (SWATCH + GAP)
            ring = theme.round_rect(self.grid_canvas, x - 2, y - 2,
                                    x + SWATCH + 2, y + SWATCH + 2, radius=8,
                                    fill="", outline="")
            body = theme.round_rect(self.grid_canvas, x, y, x + SWATCH, y + SWATCH,
                                    radius=6, fill=color,
                                    outline=theme.PANEL_EDGE, width=1)
            self._ring_ids.append(ring)
            self._swatch_ids.append(body)
        self.grid_canvas.bind("<Button-1>", self._grid_click)

        current = tk.Frame(self, bg=theme.PANEL)
        current.pack(fill="x", padx=14, pady=(10, 2))
        tk.Label(current, text="USING", font=theme.F_TINY, bg=theme.PANEL,
                 fg=theme.INK_SOFT).pack(side="left")
        self.current_canvas = tk.Canvas(current, width=52, height=30,
                                        bg=theme.PANEL, highlightthickness=0)
        self.current_canvas.pack(side="left", padx=8)
        self._current_id = theme.round_rect(self.current_canvas, 1, 1, 51, 29,
                                            radius=8, fill=self.color,
                                            outline=theme.INK, width=1)
        self.hex_label = tk.Label(current, text=self.color, font=theme.F_MONO,
                                  bg=theme.PANEL, fg=theme.INK_SOFT)
        self.hex_label.pack(side="left")

        theme.Chip(self, "Mix a colour…", self.mix).pack(padx=14, pady=(8, 6))

        tk.Label(self, text="JUST USED", font=theme.F_TINY, bg=theme.PANEL,
                 fg=theme.INK_SOFT, anchor="w").pack(fill="x", padx=14)
        recent_width = RECENT_SLOTS * (SWATCH + GAP) - GAP
        self.recent_canvas = tk.Canvas(self, width=recent_width, height=SWATCH,
                                       bg=theme.PANEL, highlightthickness=0,
                                       cursor="hand2")
        self.recent_canvas.pack(padx=14, pady=(4, 12))
        self._recent_ids = []
        for slot in range(RECENT_SLOTS):
            x = slot * (SWATCH + GAP)
            self._recent_ids.append(theme.round_rect(
                self.recent_canvas, x, 0, x + SWATCH, SWATCH, radius=6,
                fill=theme.PANEL, outline=theme.PANEL_EDGE, width=1))
        self.recent_canvas.bind("<Button-1>", self._recent_click)

    # -- picking ----------------------------------------------------------
    def _grid_click(self, event):
        col = int(event.x) // (SWATCH + GAP)
        row = int(event.y) // (SWATCH + GAP)
        index = row * COLUMNS + col
        if 0 <= col < COLUMNS and 0 <= index < len(SWATCHES):
            self.choose(SWATCHES[index])

    def _recent_click(self, event):
        slot = int(event.x) // (SWATCH + GAP)
        if 0 <= slot < len(self.recent):
            self.choose(self.recent[slot])

    def mix(self):
        chosen = colorchooser.askcolor(color=self.color, title="Mix a colour")
        if chosen and chosen[1]:
            self.choose(chosen[1].lower())

    def choose(self, color, remember=True):
        self.color = color
        self.current_canvas.itemconfig(self._current_id, fill=color)
        self.hex_label.config(text=color)
        for index, ring in enumerate(self._ring_ids):
            lit = SWATCHES[index] == color
            self.grid_canvas.itemconfig(ring, outline=theme.INK if lit else "",
                                        width=2 if lit else 1)
        if remember:
            self.remember(color)
        if self.on_pick:
            self.on_pick(color)

    def remember(self, color):
        if color in self.recent:
            self.recent.remove(color)
        self.recent.insert(0, color)
        del self.recent[RECENT_SLOTS:]
        for slot, item in enumerate(self._recent_ids):
            fill = self.recent[slot] if slot < len(self.recent) else theme.PANEL
            self.recent_canvas.itemconfig(item, fill=fill)

    # -- for the controller's shoulder buttons ----------------------------
    def step(self, direction: int):
        try:
            index = SWATCHES.index(self.color)
        except ValueError:
            index = 0
        self.choose(SWATCHES[(index + direction) % len(SWATCHES)])
