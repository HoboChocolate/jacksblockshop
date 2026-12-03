"""The 3-D block you can grab and spin."""

from __future__ import annotations

import tkinter as tk

from . import cube, theme


class CubeView(tk.Frame):
    """Draws the block as real squares, so it is pixel-for-pixel honest."""

    def __init__(self, master, block, size=300):
        super().__init__(master, bg=theme.PANEL, highlightthickness=1,
                         highlightbackground=theme.PANEL_EDGE)
        self.block = block
        self.size = size
        self.yaw = cube.DEFAULT_YAW
        self.pitch = cube.DEFAULT_PITCH
        self.zoom = 1.0

        theme.heading(self, "The block").pack(fill="x", padx=10, pady=(8, 4))

        self.canvas = tk.Canvas(self, width=size, height=size,
                                bg=theme.CANVAS_DARK, highlightthickness=0,
                                cursor="fleur")
        self.canvas.pack(padx=10)

        # A soft patch under the block so it does not float in nothing.
        self.canvas.create_oval(size * 0.18, size * 0.80, size * 0.82,
                                size * 0.93, fill="#171b23", outline="")

        self._pool = []
        self._fills = []
        self._states = []
        self._shown = 0
        self._pending = None
        self._dragging = False
        self._last = (0, 0)
        self._spinning = False
        self._spin_job = None

        hint = tk.Label(self, text="drag to turn it · scroll to zoom",
                        font=theme.F_SMALL, bg=theme.PANEL, fg=theme.INK_SOFT)
        hint.pack(pady=(4, 0))

        controls = tk.Frame(self, bg=theme.PANEL)
        controls.pack(pady=(4, 9))
        theme.button(controls, "Straighten up", self.reset_view).pack(side="left", padx=3)
        self.spin_button = theme.button(controls, "Spin it", self.toggle_spin)
        self.spin_button.pack(side="left", padx=3)

        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Button-4>", lambda _e: self._zoom(1.1))
        self.canvas.bind("<Button-5>", lambda _e: self._zoom(1 / 1.1))

        self.redraw()

    # -- camera -----------------------------------------------------------
    def _press(self, event):
        self._dragging = True
        self._last = (event.x, event.y)

    def _drag(self, event):
        if not self._dragging:
            return
        dx = event.x - self._last[0]
        dy = event.y - self._last[1]
        self._last = (event.x, event.y)
        self.yaw = (self.yaw + dx * 0.7) % 360
        self.pitch = max(-89.0, min(89.0, self.pitch + dy * 0.7))
        self.request_redraw(coarse=True)

    def _release(self, _event):
        self._dragging = False
        self.request_redraw()

    def _zoom(self, factor):
        self.zoom = max(0.55, min(1.9, self.zoom * factor))
        self.request_redraw()

    def reset_view(self):
        self.yaw = cube.DEFAULT_YAW
        self.pitch = cube.DEFAULT_PITCH
        self.zoom = 1.0
        self.request_redraw()

    def nudge(self, dyaw, dpitch):
        """Used by the controller's right stick."""
        self.yaw = (self.yaw + dyaw) % 360
        self.pitch = max(-89.0, min(89.0, self.pitch + dpitch))
        self.request_redraw(coarse=True)

    def toggle_spin(self):
        self._spinning = not self._spinning
        self.spin_button.config(text="Stop spinning" if self._spinning else "Spin it")
        if self._spinning:
            self._spin_tick()
        elif self._spin_job is not None:
            self.after_cancel(self._spin_job)
            self._spin_job = None
            self.request_redraw()

    def _spin_tick(self):
        if not self._spinning:
            return
        self.yaw = (self.yaw + 2.0) % 360
        self.redraw(step=2)
        self._spin_job = self.after(45, self._spin_tick)

    # -- drawing ----------------------------------------------------------
    def request_redraw(self, coarse=False):
        """Never redraw more than about 25 times a second."""
        if self._pending is not None:
            return
        delay = 16 if coarse else 40
        self._pending = self.after(delay, lambda: self._flush(coarse))

    def _flush(self, coarse):
        self._pending = None
        self.redraw(step=3 if coarse else 1)

    def set_block(self, block):
        self.block = block
        self.redraw()

    def redraw(self, step=1):
        if self._dragging and step == 1:
            step = 3
        scale = self.size * 0.40 * self.zoom
        centre = self.size / 2
        quads = cube.project_quads(
            self.block, self.yaw, self.pitch, scale, centre, centre * 0.96, step
        )
        canvas = self.canvas
        for index, (coords, fill) in enumerate(quads):
            if index < len(self._pool):
                item = self._pool[index]
                canvas.coords(item, *coords)
                if self._fills[index] != fill:
                    canvas.itemconfig(item, fill=fill)
                    self._fills[index] = fill
                if not self._states[index]:
                    canvas.itemconfig(item, state="normal")
                    self._states[index] = True
            else:
                item = canvas.create_polygon(*coords, fill=fill, outline="")
                self._pool.append(item)
                self._fills.append(fill)
                self._states.append(True)
        for index in range(len(quads), self._shown):
            if index < len(self._states) and self._states[index]:
                canvas.itemconfig(self._pool[index], state="hidden")
                self._states[index] = False
        self._shown = len(quads)
