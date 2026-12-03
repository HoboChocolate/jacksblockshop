"""The big 16x16 painting grid in the middle of the window."""

from __future__ import annotations

import tkinter as tk

from . import theme
from .model import GRID


class PaintCanvas(tk.Frame):
    """Shows one face. Reports which square was touched; it changes no data."""

    def __init__(self, master, cell=26, on_press=None, on_drag=None,
                 on_release=None, on_hover=None):
        super().__init__(master, bg=theme.PAPER)
        self.cell = cell
        self.on_press = on_press
        self.on_drag = on_drag
        self.on_release = on_release
        self.on_hover = on_hover

        size = GRID * cell
        self.canvas = tk.Canvas(
            self, width=size, height=size, bg=theme.CHECKER_A,
            highlightthickness=0, cursor="crosshair",
        )
        self.canvas.pack()

        # 1. see-through checkerboard
        for y in range(GRID):
            for x in range(GRID):
                shade = theme.CHECKER_A if (x + y) % 2 == 0 else theme.CHECKER_B
                self.canvas.create_rectangle(
                    x * cell, y * cell, (x + 1) * cell, (y + 1) * cell,
                    fill=shade, outline="",
                )
        # 2. the pixels themselves (empty fill lets the checkerboard show)
        self._pixel_ids = []
        for y in range(GRID):
            for x in range(GRID):
                self._pixel_ids.append(
                    self.canvas.create_rectangle(
                        x * cell, y * cell, (x + 1) * cell, (y + 1) * cell,
                        fill="", outline="",
                    )
                )
        # 3. grid lines
        self._grid_ids = []
        for i in range(GRID + 1):
            pos = i * cell
            self._grid_ids.append(
                self.canvas.create_line(pos, 0, pos, size, fill=theme.GRID_LINE)
            )
            self._grid_ids.append(
                self.canvas.create_line(0, pos, size, pos, fill=theme.GRID_LINE)
            )
        # 4. where the cursor is (two rings so it shows up on any colour)
        self._cursor_outer = self.canvas.create_rectangle(
            0, 0, cell, cell, outline="#000000", width=3
        )
        self._cursor_inner = self.canvas.create_rectangle(
            0, 0, cell, cell, outline="#ffffff", width=1
        )
        # 5. rounded corners and a hairline, to match the rest of the shop
        self._round_off(size, radius=10)
        # 6. shape preview for the line and box tools
        self._preview = None
        self.cursor = (0, 0)
        self.set_cursor(0, 0)

        self.canvas.bind("<Button-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<Leave>", lambda _e: self._hover_out())

    def _round_off(self, size, radius=10):
        """tkinter canvases are square, so paint the corners out by hand."""
        import math

        bg = theme.PAPER
        for corner in ("nw", "ne", "se", "sw"):
            cx = radius if "w" in corner else size - radius
            cy = radius if "n" in corner else size - radius
            start = {"nw": 180, "ne": 270, "se": 0, "sw": 90}[corner]
            points = []
            for step in range(13):
                angle = math.radians(start + 90 * step / 12)
                points.extend((cx + radius * math.cos(angle),
                               cy + radius * math.sin(angle)))
            box_x = 0 if "w" in corner else size
            box_y = 0 if "n" in corner else size
            points.extend((box_x, box_y))
            self.canvas.create_polygon(points, fill=bg, outline=bg, width=2)
        self.canvas.create_polygon(
            theme.round_points(1, 1, size - 1, size - 1, radius),
            fill="", outline=theme.PANEL_EDGE, width=2,
        )

    # -- geometry ---------------------------------------------------------
    def cell_at(self, event):
        x = int(self.canvas.canvasx(event.x)) // self.cell
        y = int(self.canvas.canvasy(event.y)) // self.cell
        if 0 <= x < GRID and 0 <= y < GRID:
            return x, y
        return None

    # -- mouse ------------------------------------------------------------
    def _press(self, event):
        spot = self.cell_at(event)
        if spot and self.on_press:
            self.set_cursor(*spot)
            self.on_press(*spot)

    def _motion(self, event):
        spot = self.cell_at(event)
        if spot:
            self.set_cursor(*spot)
            if self.on_drag:
                self.on_drag(*spot)

    def _release(self, event):
        spot = self.cell_at(event)
        if self.on_release:
            self.on_release(*(spot if spot else self.cursor))

    def _hover(self, event):
        spot = self.cell_at(event)
        if spot:
            self.set_cursor(*spot)
            if self.on_hover:
                self.on_hover(*spot)

    def _hover_out(self):
        if self.on_hover:
            self.on_hover(None, None)

    # -- drawing ----------------------------------------------------------
    def set_cursor(self, x, y):
        self.cursor = (x, y)
        c = self.cell
        box = (x * c, y * c, (x + 1) * c, (y + 1) * c)
        self.canvas.coords(self._cursor_outer, *box)
        self.canvas.coords(self._cursor_inner, box[0] + 1, box[1] + 1,
                           box[2] - 1, box[3] - 1)

    def set_pixel(self, x, y, color):
        self.canvas.itemconfig(self._pixel_ids[y * GRID + x], fill=color or "")

    def refresh(self, face):
        for index, color in enumerate(face.pixels):
            self.canvas.itemconfig(self._pixel_ids[index], fill=color or "")

    def show_grid(self, visible: bool):
        state = "normal" if visible else "hidden"
        for item in self._grid_ids:
            self.canvas.itemconfig(item, state=state)

    def preview_shape(self, kind, start, end):
        """Dashed outline while dragging the line or box tool."""
        self.clear_preview()
        c = self.cell
        x0, y0 = start
        x1, y1 = end
        if kind == "line":
            self._preview = self.canvas.create_line(
                x0 * c + c / 2, y0 * c + c / 2, x1 * c + c / 2, y1 * c + c / 2,
                fill="#ffffff", width=2, dash=(4, 3),
            )
        else:
            self._preview = self.canvas.create_rectangle(
                min(x0, x1) * c, min(y0, y1) * c,
                (max(x0, x1) + 1) * c, (max(y0, y1) + 1) * c,
                outline="#ffffff", width=2, dash=(4, 3),
            )

    def clear_preview(self):
        if self._preview is not None:
            self.canvas.delete(self._preview)
            self._preview = None
