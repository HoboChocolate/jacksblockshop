"""Shared colours, fonts and button helpers so the app looks like one thing."""

from __future__ import annotations

import tkinter as tk

PAPER = "#f4f1ea"       # main background
PANEL = "#e7e2d6"       # side panels
PANEL_EDGE = "#cfc8b6"
INK = "#2c2a26"         # text
INK_SOFT = "#6d675c"
ACCENT = "#e4622c"      # Block Shop orange
ACCENT_DARK = "#c54d1d"
ACCENT_SOFT = "#f7d8c8"
SELECT = "#2f8f6b"      # linked-face green
SELECT_SOFT = "#cfe8de"
PRIMARY_RING = "#e4622c"
CANVAS_DARK = "#1e222c"  # behind the 3-D block
CHECKER_A = "#d9d4c7"    # see-through pixels
CHECKER_B = "#c7c1b2"
GRID_LINE = "#a9a293"

FONT = "DejaVu Sans"
F_TITLE = (FONT, 25, "bold")
F_SUB = (FONT, 11, "italic")
F_HEAD = (FONT, 11, "bold")
F_BODY = (FONT, 10)
F_SMALL = (FONT, 9)
F_BTN = (FONT, 10, "bold")
F_MONO = ("DejaVu Sans Mono", 9)


def button(master, text, command, kind="plain", **kwargs):
    """A flat, friendly, finger-sized button."""
    if kind == "accent":
        bg, fg, active = ACCENT, "#ffffff", ACCENT_DARK
    elif kind == "go":
        bg, fg, active = SELECT, "#ffffff", "#246f53"
    else:
        bg, fg, active = "#ffffff", INK, ACCENT_SOFT
    options = dict(
        text=text,
        command=command,
        font=F_BTN,
        bg=bg,
        fg=fg,
        activebackground=active,
        activeforeground=fg,
        relief="flat",
        bd=0,
        highlightthickness=1,
        highlightbackground=PANEL_EDGE,
        padx=10,
        pady=6,
        cursor="hand2",
    )
    options.update(kwargs)
    return tk.Button(master, **options)


def heading(master, text, **kwargs):
    options = dict(text=text, font=F_HEAD, bg=PANEL, fg=INK, anchor="w")
    options.update(kwargs)
    return tk.Label(master, **options)


def panel(master, **kwargs):
    options = dict(bg=PANEL, highlightthickness=1, highlightbackground=PANEL_EDGE)
    options.update(kwargs)
    return tk.Frame(master, **options)
