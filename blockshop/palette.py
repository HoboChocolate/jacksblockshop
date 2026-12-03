"""Colour swatches, the current colour, and the last few colours used."""

from __future__ import annotations

import tkinter as tk
from tkinter import colorchooser

from . import theme

# Minecraft's sixteen dyes on the top row, handy natural tones underneath.
SWATCHES = [
    "#f9fffe", "#9d9d97", "#474f52", "#1d1d21",
    "#835432", "#b02e26", "#f9801d", "#fed83d",
    "#80c71f", "#5e7c16", "#169c9c", "#3ab3da",
    "#3c44aa", "#8932b8", "#c74ebd", "#f38baa",
    "#7f7f7f", "#5d9c3c", "#dbd3a0", "#9c7f4e",
    "#4a7a2a", "#3f76e4", "#ff6d00", "#d8d8d8",
    "#fcee4b", "#4aedd9", "#c0252a", "#15121f",
    "#ffffff", "#343434", "#6b2b2b", "#2d7f4f",
]
COLUMNS = 8
SWATCH = 26
RECENT_SLOTS = 8


class PaletteBar(tk.Frame):
    def __init__(self, master, on_pick=None):
        super().__init__(master, bg=theme.PANEL)
        self.on_pick = on_pick
        self.color = "#b02e26"
        self.recent = []

        theme.heading(self, "Colours").pack(fill="x", padx=10, pady=(8, 4))

        rows = (len(SWATCHES) + COLUMNS - 1) // COLUMNS
        self.grid_canvas = tk.Canvas(
            self, width=COLUMNS * SWATCH + 1, height=rows * SWATCH + 1,
            bg=theme.PANEL, highlightthickness=0, cursor="hand2",
        )
        self.grid_canvas.pack(padx=10)
        for index, color in enumerate(SWATCHES):
            col, row = index % COLUMNS, index // COLUMNS
            self.grid_canvas.create_rectangle(
                col * SWATCH + 1, row * SWATCH + 1,
                (col + 1) * SWATCH, (row + 1) * SWATCH,
                fill=color, outline=theme.PANEL, width=1,
            )
        self.grid_canvas.bind("<Button-1>", self._grid_click)

        current_row = tk.Frame(self, bg=theme.PANEL)
        current_row.pack(fill="x", padx=10, pady=(10, 2))
        tk.Label(current_row, text="Using", font=theme.F_SMALL,
                 bg=theme.PANEL, fg=theme.INK_SOFT).pack(side="left")
        self.current_swatch = tk.Canvas(current_row, width=46, height=28,
                                        highlightthickness=1,
                                        highlightbackground=theme.INK)
        self.current_swatch.pack(side="left", padx=6)
        self.current_swatch.create_rectangle(0, 0, 60, 40, fill=self.color,
                                             outline="", tags="fill")
        self.hex_label = tk.Label(current_row, text=self.color, font=theme.F_MONO,
                                  bg=theme.PANEL, fg=theme.INK)
        self.hex_label.pack(side="left")

        theme.button(self, "Mix a colour...", self.mix).pack(
            fill="x", padx=10, pady=(4, 6)
        )

        tk.Label(self, text="Just used", font=theme.F_SMALL, bg=theme.PANEL,
                 fg=theme.INK_SOFT, anchor="w").pack(fill="x", padx=10)
        self.recent_canvas = tk.Canvas(
            self, width=RECENT_SLOTS * SWATCH + 1, height=SWATCH + 1,
            bg=theme.PANEL, highlightthickness=0, cursor="hand2",
        )
        self.recent_canvas.pack(padx=10, pady=(2, 10))
        self._recent_ids = []
        for slot in range(RECENT_SLOTS):
            self._recent_ids.append(self.recent_canvas.create_rectangle(
                slot * SWATCH + 1, 1, (slot + 1) * SWATCH, SWATCH,
                fill=theme.PANEL, outline=theme.PANEL_EDGE,
            ))
        self.recent_canvas.bind("<Button-1>", self._recent_click)

    # -- picking ----------------------------------------------------------
    def _grid_click(self, event):
        col = int(event.x) // SWATCH
        row = int(event.y) // SWATCH
        index = row * COLUMNS + col
        if 0 <= col < COLUMNS and 0 <= index < len(SWATCHES):
            self.choose(SWATCHES[index])

    def _recent_click(self, event):
        slot = int(event.x) // SWATCH
        if 0 <= slot < len(self.recent):
            self.choose(self.recent[slot])

    def mix(self):
        chosen = colorchooser.askcolor(color=self.color, title="Mix a colour")
        if chosen and chosen[1]:
            self.choose(chosen[1].lower())

    def choose(self, color, remember=True):
        self.color = color
        self.current_swatch.itemconfig("fill", fill=color)
        self.hex_label.config(text=color)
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
