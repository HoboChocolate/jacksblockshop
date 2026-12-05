"""Shared look and feel.

The colours and shapes here follow the web version of the Block Shop on
hobochocolate.com, because that is the one Jack liked. tkinter has no rounded
buttons of its own, so the buttons are drawn on little canvases instead.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

# ---------------------------------------------------------------- colours
PAPER = "#faf6f0"        # the page
PANEL = "#f1e8dc"        # raised panels
PANEL_EDGE = "#e2d5c4"   # hairlines
INK = "#2a1a12"          # main text, and the filled buttons
INK_SOFT = "#6b5848"     # quieter text
FOIL = "#c9a227"         # gold
FOIL_DEEP = "#8a6e12"    # gold that stays readable on paper
SELECT = "#8a6e12"       # a linked side
CANVAS_DARK = "#1e222c"  # behind the block
CHECKER_A = "#e6ded2"    # see-through squares
CHECKER_B = "#d8cdbd"
GRID_LINE = "#3b2e24"   # dark, so it barely shows over dark paint

RADIUS = 14

# ------------------------------------------------------------------ fonts
_BODY_CHOICES = ("Archivo", "Inter", "Noto Sans", "Cantarell", "DejaVu Sans")
_DISPLAY_CHOICES = ("Fraunces", "Georgia", "Noto Serif", "DejaVu Serif")

FONT = "DejaVu Sans"
DISPLAY = "DejaVu Serif"


def pick_fonts():
    """Called once a window exists: use the nicest families installed."""
    global FONT, DISPLAY
    try:
        available = set(tkfont.families())
    except tk.TclError:
        return
    for name in _BODY_CHOICES:
        if name in available:
            FONT = name
            break
    for name in _DISPLAY_CHOICES:
        if name in available:
            DISPLAY = name
            break
    _rebuild_fonts()


F_TITLE = (DISPLAY, 26, "bold")
F_SUB = (FONT, 11)
F_HEAD = (FONT, 10, "bold")
F_BODY = (FONT, 10)
F_SMALL = (FONT, 9)
F_TINY = (FONT, 8, "bold")
F_CHIP = (FONT, 10)
F_MONO = ("DejaVu Sans Mono", 9)


def _rebuild_fonts():
    global F_TITLE, F_SUB, F_HEAD, F_BODY, F_SMALL, F_TINY, F_CHIP
    F_TITLE = (DISPLAY, 26, "bold")
    F_SUB = (FONT, 11)
    F_HEAD = (FONT, 10, "bold")
    F_BODY = (FONT, 10)
    F_SMALL = (FONT, 9)
    F_TINY = (FONT, 8, "bold")
    F_CHIP = (FONT, 10)


# --------------------------------------------------------------- drawing
def round_points(x1, y1, x2, y2, radius, steps=7):
    """Corner points for a rounded rectangle, for create_polygon."""
    import math

    radius = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = []
    corners = (
        (x2 - radius, y2 - radius, 0),      # bottom right
        (x1 + radius, y2 - radius, 90),     # bottom left
        (x1 + radius, y1 + radius, 180),    # top left
        (x2 - radius, y1 + radius, 270),    # top right
    )
    for cx, cy, start in corners:
        for step in range(steps + 1):
            angle = math.radians(start + 90 * step / steps)
            points.extend((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


def round_rect(canvas, x1, y1, x2, y2, radius=RADIUS, **options):
    """A rounded rectangle on a canvas. Returns the item id."""
    return canvas.create_polygon(
        round_points(x1, y1, x2, y2, radius), smooth=False, **options
    )


# ----------------------------------------------------------------- chips
class Chip(tk.Canvas):
    """A pill-shaped button, drawn rather than borrowed from the toolkit.

    kind: "plain" (outlined), "solid" (filled, for the one main action).
    Call set_on(True) to show it as the current choice.
    """

    PAD_X, PAD_Y = 15, 7

    def __init__(self, master, text, command=None, kind="plain",
                 min_width=0, bg=PANEL, font=None, **kwargs):
        self.command = command
        self.kind = kind
        self.bg = bg
        self.on = False
        self.hover = False
        self._text = text
        self._font = font or F_CHIP

        probe = tkfont.Font(family=self._font[0], size=self._font[1],
                            weight=self._font[2] if len(self._font) > 2 else "normal")
        width = max(min_width, probe.measure(text) + self.PAD_X * 2)
        height = probe.metrics("linespace") + self.PAD_Y * 2

        super().__init__(master, width=width, height=height, bg=bg,
                         highlightthickness=0, bd=0, cursor="hand2", **kwargs)
        # NB: never call these _w / _h - tkinter uses _w for the widget path
        self._chip_w, self._chip_h = width, height
        self._shape = round_rect(self, 1, 1, width - 1, height - 1,
                                 radius=height / 2 - 1, fill=PAPER,
                                 outline=PANEL_EDGE, width=1)
        self._label = self.create_text(width / 2, height / 2 + 1, text=text,
                                       font=self._font, fill=INK)
        self._repaint()

        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonRelease-1>", self._click)

    # -- looks ------------------------------------------------------------
    def _repaint(self):
        if self.on or self.kind == "solid":
            fill, text, edge = INK, PAPER, INK
            if self.hover:
                fill = edge = FOIL_DEEP
        else:
            fill, text = PAPER, INK
            edge = FOIL_DEEP if self.hover else PANEL_EDGE
        self.itemconfig(self._shape, fill=fill, outline=edge)
        self.itemconfig(self._label, fill=text)

    def _enter(self, _event=None):
        self.hover = True
        self._repaint()

    def _leave(self, _event=None):
        self.hover = False
        self._repaint()

    def _click(self, _event=None):
        inside_x = 0 <= self.winfo_pointerx() - self.winfo_rootx() <= self._chip_w
        inside_y = 0 <= self.winfo_pointery() - self.winfo_rooty() <= self._chip_h
        if inside_x and inside_y:
            if self.command:
                self.command()

    # -- state ------------------------------------------------------------
    def set_on(self, value: bool):
        if self.on != bool(value):
            self.on = bool(value)
            self._repaint()

    def set_text(self, text: str):
        self._text = text
        self.itemconfig(self._label, text=text)


# --------------------------------------------------------------- helpers
def button(master, text, command, kind="plain", **kwargs):
    """Older call sites ask for a button; they get a pill-shaped Chip."""
    solid = kind in ("accent", "go", "solid")
    width = kwargs.pop("width", 0)
    for ignored in ("anchor", "padx", "pady", "bd", "relief", "font",
                    "highlightthickness", "highlightbackground", "fg", "bg",
                    "activebackground", "activeforeground", "cursor"):
        kwargs.pop(ignored, None)
    return Chip(master, text, command, kind="solid" if solid else "plain",
                min_width=width * 9 if width else 0, **kwargs)


def heading(master, text, **kwargs):
    options = dict(text=text, font=F_HEAD, bg=PANEL, fg=INK_SOFT, anchor="w")
    options.update(kwargs)
    label = tk.Label(master, **options)
    return label


def panel(master, **kwargs):
    options = dict(bg=PANEL, highlightthickness=1, highlightbackground=PANEL_EDGE)
    options.update(kwargs)
    return tk.Frame(master, **options)


def chip_row(master, bg=PANEL):
    return tk.Frame(master, bg=bg)
