"""Jack's Block Shop: the window, the tools and everything wired together."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, APP_SUBTITLE, __version__
from . import controller as pad
from . import mcassets, mcexport, music as tunes, pngio, theme
from .cubeview import CubeView
from .facestrip import FaceStrip
from .model import (
    FACE_LABEL,
    FACES,
    GRID,
    LINK_PRESETS,
    STRIP_ORDER,
    Block,
    History,
    box_cells,
    line_cells,
    safe_name,
)
from .painter import PaintCanvas
from .palette import PaletteBar

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOCKS_DIR = os.path.join(PROJECT_DIR, "blocks")

# The four Jack reaches for are always out; the shape tools live under "More".
BASIC_TOOLS = (
    ("pencil", "Pencil", "p"),
    ("eraser", "Rub out", "e"),
    ("fill", "Fill", "f"),
    ("pick", "Pick colour", "i"),
)
EXTRA_TOOLS = (
    ("line", "Line", "l"),
    ("box", "Box", "b"),
    ("boxfill", "Solid box", "n"),
)
TOOLS = BASIC_TOOLS + EXTRA_TOOLS

# Sound -> How loud. Kept to a few steps rather than a slider: it is one
# click from the menu, and there is no sensible use for 41% of the way up.
MUSIC_LEVELS = (
    ("Very quiet", 0.25),
    ("Quiet", 0.40),
    ("Medium", 0.55),
    ("Louder", 0.80),
)
EXTRA_KEYS = tuple(key for key, _label, _hotkey in EXTRA_TOOLS)


class BlockShop:
    def __init__(self, root, open_path=None, use_controller=True):
        self.root = root
        self.block = Block("new_block")
        self.history = History(self.block)
        self.path = None
        self.dirty = False
        self.selected = {"north"}
        self.primary = "north"
        self.tool = "pencil"
        self.stroke_start = (0, 0)
        self.last_cell = (0, 0)
        self._tool_buttons = {}
        self._toggle_chips = {}
        self.pad_capture = None

        self.mirror_x = tk.BooleanVar(value=False)
        self.mirror_y = tk.BooleanVar(value=False)
        self.show_grid = tk.BooleanVar(value=True)
        self.controller_on = tk.BooleanVar(value=use_controller)
        self.music = tunes.Music(volume=tunes.load_volume())
        self.music_on = tk.BooleanVar(value=False)
        self.music_volume = tk.DoubleVar(value=self.music.volume)

        theme.pick_fonts()
        # Measure the screen before anything is built, so every piece
        # below can ask for a size that will actually fit on it.
        theme.fit_to_screen(root)
        self._style_ttk()
        root.title(APP_NAME)
        root.configure(bg=theme.PAPER)
        root.minsize(theme.scaled(1120), theme.scaled(740))

        self._build_menu()
        self._build_header()
        self._build_body()
        self._build_strip()
        self._build_status()
        self._bind_keys()

        os.makedirs(BLOCKS_DIR, exist_ok=True)
        self.after_selection()
        self.canvas.show_grid(True)

        self.mapping = pad.Mapping.load()
        self.controller = pad.Controller()
        self.pad_state = pad.PadState(self.mapping)
        if use_controller:
            self.controller.start()
        self.root.after(30, self._pad_tick)

        # Switched on last time? Start it once the window is up, so the
        # first render never delays the app appearing.
        if tunes.load_preference() and self.music.available():
            self.music_on.set(True)
            self.root.after(600, self._music_begin)

        root.protocol("WM_DELETE_WINDOW", self.quit)
        self._open_no_bigger_than_the_screen()
        if open_path:
            self.load_file(open_path)

    def _open_no_bigger_than_the_screen(self):
        """Open at the size the window wants, or the screen, whichever is
        smaller.

        Without this a window that still wants more room than the screen
        has opens with its own edges off the desktop, where they cannot
        be grabbed to resize it. The smallest size set above is well
        under any screen, so it stays resizable either way.
        """
        self.root.update_idletasks()
        room_w = self.root.winfo_screenwidth() - theme.SCREEN_MARGIN_W
        room_h = self.root.winfo_screenheight() - theme.SCREEN_MARGIN_H
        wants_w = self.root.winfo_reqwidth()
        wants_h = self.root.winfo_reqheight()
        self.root.geometry("%dx%d" % (min(wants_w, room_w),
                                      min(wants_h, room_h)))

    # ------------------------------------------------------------------ UI
    def _style_ttk(self):
        """Drag the few ttk widgets we use into the same colour scheme."""
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        for widget in ("TCombobox", "TSpinbox"):
            style.configure(
                widget,
                fieldbackground=theme.PAPER, background=theme.PANEL,
                foreground=theme.INK, arrowcolor=theme.INK_SOFT,
                bordercolor=theme.PANEL_EDGE, lightcolor=theme.PANEL_EDGE,
                darkcolor=theme.PANEL_EDGE, relief="flat",
            )
        style.map("TCombobox",
                  fieldbackground=[("readonly", theme.PAPER)],
                  foreground=[("readonly", theme.INK)],
                  bordercolor=[("focus", theme.FOIL_DEEP)])

    def _build_menu(self):
        bar = tk.Menu(self.root)

        file_menu = tk.Menu(bar, tearoff=0)
        file_menu.add_command(label="New block", accelerator="Ctrl+N", command=self.new_block)
        file_menu.add_command(label="Open...", accelerator="Ctrl+O", command=self.open_block)
        file_menu.add_command(label="Save", accelerator="Ctrl+S", command=self.save)
        file_menu.add_command(label="Save as...", command=self.save_as)
        file_menu.add_separator()
        file_menu.add_command(label="Start from a Minecraft texture...", command=self.start_from_texture)
        file_menu.add_command(label="Bring in a PNG...", command=self.import_png)
        file_menu.add_separator()
        file_menu.add_command(label="Save the six textures as PNGs...", command=self.export_pngs)
        file_menu.add_command(
            label="Put it in Minecraft...", accelerator="Ctrl+M", command=self.export_pack
        )
        file_menu.add_separator()
        file_menu.add_command(label="Quit", command=self.quit)
        bar.add_cascade(label="File", menu=file_menu)

        edit_menu = tk.Menu(bar, tearoff=0)
        edit_menu.add_command(label="Undo", accelerator="Ctrl+Z", command=self.undo)
        edit_menu.add_command(label="Redo", accelerator="Ctrl+Y", command=self.redo)
        edit_menu.add_separator()
        edit_menu.add_command(label="Empty this side", command=self.clear_face)
        edit_menu.add_command(label="Flood this side with the colour", command=self.fill_face)
        edit_menu.add_command(label="Copy this side onto the linked ones", command=self.copy_to_linked)
        edit_menu.add_separator()
        edit_menu.add_checkbutton(label="Mirror left and right",
                                  variable=self.mirror_x, command=self.sync_toggles)
        edit_menu.add_checkbutton(label="Mirror top and bottom",
                                  variable=self.mirror_y, command=self.sync_toggles)
        edit_menu.add_checkbutton(
            label="Show the grid", variable=self.show_grid,
            command=lambda: (self.canvas.show_grid(self.show_grid.get()),
                             self.sync_toggles()),
        )
        bar.add_cascade(label="Edit", menu=edit_menu)

        block_menu = tk.Menu(bar, tearoff=0)
        block_menu.add_command(label="Block details...", command=self.edit_attributes)
        bar.add_cascade(label="Block", menu=block_menu)

        sound_menu = tk.Menu(bar, tearoff=0)
        sound_menu.add_checkbutton(
            label="Background music", variable=self.music_on,
            command=self.toggle_music)
        volume_menu = tk.Menu(sound_menu, tearoff=0)
        for label, level in MUSIC_LEVELS:
            volume_menu.add_radiobutton(
                label=label, value=level, variable=self.music_volume,
                command=self.change_music_volume)
        sound_menu.add_cascade(label="How loud", menu=volume_menu)
        bar.add_cascade(label="Sound", menu=sound_menu)

        pad_menu = tk.Menu(bar, tearoff=0)
        pad_menu.add_checkbutton(
            label="Use a controller", variable=self.controller_on,
            command=self.toggle_controller,
        )
        pad_menu.add_command(label="Set up the controller...", command=self.setup_controller)
        bar.add_cascade(label="Controller", menu=pad_menu)

        help_menu = tk.Menu(bar, tearoff=0)
        help_menu.add_command(label="How to use it", command=self.show_help)
        help_menu.add_command(label="About", command=self.show_about)
        bar.add_cascade(label="Help", menu=help_menu)

        self.root.config(menu=bar)

    def _build_header(self):
        header = tk.Frame(self.root, bg=theme.PAPER)
        header.grid(row=0, column=0, columnspan=3, sticky="ew", padx=theme.scaled(14), pady=(theme.scaled(10), theme.scaled(4)))

        titles = tk.Frame(header, bg=theme.PAPER)
        titles.pack(side="left")
        tk.Label(titles, text=APP_NAME, font=theme.F_TITLE, bg=theme.PAPER,
                 fg=theme.INK).pack(side="left")
        tk.Label(titles, text=APP_SUBTITLE, font=theme.F_SUB, bg=theme.PAPER,
                 fg=theme.FOIL_DEEP).pack(side="left", padx=(theme.scaled(8), 0), pady=(theme.scaled(10), 0))

        # The block's name now lives under the 3-D block, next to the
        # buttons that use it, rather than up here away from everything.

    def _build_body(self):
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(1, weight=1)

        # ---- left: tools, options, colours
        left = theme.panel(self.root)
        left.grid(row=1, column=0, sticky="ns", padx=(theme.scaled(14), theme.scaled(7)), pady=theme.scaled(4))

        theme.heading(left, "TOOLS").pack(fill="x", padx=theme.scaled(14), pady=(theme.scaled(12), theme.scaled(5)))
        tools = tk.Frame(left, bg=theme.PANEL)
        tools.pack(padx=theme.scaled(14))
        self._tools_frame = tools
        for index, (key, label, hotkey) in enumerate(BASIC_TOOLS):
            chip = theme.Chip(
                tools, "%s  %s" % (label, hotkey),
                lambda k=key: self.choose_tool(k), min_width=132,
            )
            chip.grid(row=index // 2, column=index % 2, padx=3, pady=3)
            self._tool_buttons[key] = chip

        self.more_chip = theme.Chip(tools, "More\u2026", self.toggle_more,
                                    min_width=132)
        self.more_chip.grid(row=2, column=0, padx=3, pady=3)

        # built now, shown only when More is pressed
        self.extra_tools = tk.Frame(left, bg=theme.PANEL)
        for index, (key, label, hotkey) in enumerate(EXTRA_TOOLS):
            chip = theme.Chip(
                self.extra_tools, "%s  %s" % (label, hotkey),
                lambda k=key: self.choose_tool(k), min_width=132,
            )
            chip.grid(row=index // 2, column=index % 2, padx=3, pady=3)
            self._tool_buttons[key] = chip
        self._more_open = False

        options = tk.Frame(left, bg=theme.PANEL)
        options.pack(padx=theme.scaled(14), pady=(theme.scaled(12), 2))
        self._toggle_chip(options, "Mirror left/right", self.mirror_x).grid(
            row=0, column=0, padx=3, pady=3)
        self._toggle_chip(options, "Mirror top/bottom", self.mirror_y).grid(
            row=0, column=1, padx=3, pady=3)
        self._toggle_chip(
            options, "Show the grid", self.show_grid,
            after=lambda: self.canvas.show_grid(self.show_grid.get()),
        ).grid(row=1, column=0, padx=3, pady=3)

        self.palette = PaletteBar(left, on_pick=lambda _c: None)
        self.palette.pack(fill="x", pady=(theme.scaled(6), theme.scaled(8)))

        # ---- centre: the painting grid
        centre = tk.Frame(self.root, bg=theme.PAPER)
        centre.grid(row=1, column=1, pady=theme.scaled(4))

        self.face_label = tk.Label(centre, text="", font=theme.F_HEAD,
                                   bg=theme.PAPER, fg=theme.INK)
        self.face_label.pack(pady=(2, theme.scaled(6)))

        self.canvas = PaintCanvas(
            centre, cell=theme.scaled(25, 11),
            on_press=self.on_press, on_drag=self.on_drag,
            on_release=self.on_release, on_hover=self.on_hover,
        )
        self.canvas.pack()

        self.coord_label = tk.Label(centre, text=" ", font=theme.F_SMALL,
                                    bg=theme.PAPER, fg=theme.INK_SOFT)
        self.coord_label.pack(pady=(theme.scaled(4), 0))

        presets = tk.Frame(centre, bg=theme.PAPER)
        presets.pack(pady=(theme.scaled(6), 0))
        tk.Label(presets, text="Link:", font=theme.F_BODY, bg=theme.PAPER,
                 fg=theme.INK_SOFT).pack(side="left", padx=(0, theme.scaled(4)))
        for label, keys in LINK_PRESETS:
            theme.button(presets, label, lambda k=keys: self.apply_preset(k)).pack(
                side="left", padx=2
            )
        theme.Chip(centre, "Copy this side onto the linked ones",
                   self.copy_to_linked).pack(pady=(theme.scaled(10), 0))

        # ---- right: the 3-D block
        right = tk.Frame(self.root, bg=theme.PAPER)
        right.grid(row=1, column=2, sticky="n", padx=(theme.scaled(7), theme.scaled(14)), pady=theme.scaled(4))
        self.cube = CubeView(right, self.block, size=theme.scaled(296, 150))
        self.cube.pack()
        chip_width = theme.scaled(310, 150)

        name_box = tk.Frame(right, bg=theme.PAPER)
        name_box.pack(fill="x", pady=(theme.scaled(12), 0))
        tk.Label(name_box, text="Block name", font=theme.F_SMALL, bg=theme.PAPER,
                 fg=theme.INK_SOFT).pack(anchor="w")
        self.name_entry = tk.Entry(name_box, font=(theme.FONT, 12),
                                   relief="flat", bg=theme.PAPER, fg=theme.INK,
                                   highlightthickness=1,
                                   highlightbackground=theme.PANEL_EDGE)
        self.name_entry.pack(fill="x", ipady=theme.scaled(3))
        self.name_entry.insert(0, self.block.name)
        self.name_entry.bind("<KeyRelease>", self._name_changed)

        theme.Chip(right, "Put it in Minecraft\u2026", self.export_pack,
                   kind="solid", min_width=chip_width).pack(pady=(theme.scaled(10), theme.scaled(6)))
        theme.Chip(right, "Block details\u2026", self.edit_attributes,
                   min_width=chip_width).pack()

    def _build_strip(self):
        self.strip = FaceStrip(self.root, cell=theme.scaled(5, 2),
                               on_click=self.strip_clicked)
        self.strip.grid(row=2, column=0, columnspan=3, sticky="ew", padx=theme.scaled(14), pady=(theme.scaled(8), theme.scaled(4)))
        for key in STRIP_ORDER:
            for sequence in ("<Button-3>", "<Control-Button-1>"):
                self.strip.bind_face(
                    key, sequence, lambda _e, k=key: self.select_face(k, "toggle")
                )

    def _build_status(self):
        bar = tk.Frame(self.root, bg=theme.PAPER)
        bar.grid(row=3, column=0, columnspan=3, sticky="ew", padx=theme.scaled(14), pady=(0, theme.scaled(8)))
        self.status = tk.Label(bar, text="Pick a colour and start painting.",
                               font=theme.F_SMALL, bg=theme.PAPER,
                               fg=theme.INK_SOFT, anchor="w")
        self.status.pack(side="left")
        self.pad_status = tk.Label(bar, text="", font=theme.F_SMALL,
                                   bg=theme.PAPER, fg=theme.INK_SOFT, anchor="e")
        self.pad_status.pack(side="right")

    def _bind_keys(self):
        root = self.root

        def guard(function):
            def handler(_event=None):
                widget = root.focus_get()
                if isinstance(widget, (tk.Entry, tk.Text, ttk.Entry, ttk.Combobox)):
                    return None
                function()
                return "break"
            return handler

        for key, label, hotkey in TOOLS:
            root.bind("<KeyPress-%s>" % hotkey, guard(lambda k=key: self.choose_tool(k)))
        root.bind("<Control-z>", lambda _e: self.undo())
        root.bind("<Control-y>", lambda _e: self.redo())
        root.bind("<Control-s>", lambda _e: self.save())
        root.bind("<Control-n>", lambda _e: self.new_block())
        root.bind("<Control-o>", lambda _e: self.open_block())
        root.bind("<Control-m>", lambda _e: self.export_pack())
        root.bind("<bracketleft>", guard(lambda: self.palette.step(-1)))
        root.bind("<bracketright>", guard(lambda: self.palette.step(1)))
        root.bind("<KeyPress-g>", guard(self._toggle_grid))
        for index, key in enumerate(STRIP_ORDER, start=1):
            root.bind("<KeyPress-%d>" % index, guard(lambda k=key: self.select_face(k)))
        for name, (dx, dy) in (
            ("Left", (-1, 0)), ("Right", (1, 0)), ("Up", (0, -1)), ("Down", (0, 1))
        ):
            root.bind("<KeyPress-%s>" % name, guard(lambda a=dx, b=dy: self.move_cursor(a, b)))
        root.bind("<space>", guard(self._paint_at_cursor))

    def _toggle_chip(self, parent, text, variable, after=None, width=132):
        """A chip that stays pressed in, standing in for a checkbox."""
        chip = theme.Chip(parent, text, None, min_width=width)

        def flip():
            variable.set(not variable.get())
            chip.set_on(variable.get())
            if after:
                after()

        chip.command = flip
        chip.set_on(variable.get())
        self._toggle_chips[text] = chip
        return chip

    def _toggle_grid(self):
        self.show_grid.set(not self.show_grid.get())
        self.canvas.show_grid(self.show_grid.get())
        self.sync_toggles()

    def sync_toggles(self):
        """The menu and the keyboard can flip these too."""
        for text, variable in (("Mirror left/right", self.mirror_x),
                               ("Mirror top/bottom", self.mirror_y),
                               ("Show the grid", self.show_grid)):
            chip = self._toggle_chips.get(text)
            if chip is not None:
                chip.set_on(variable.get())

    def _paint_at_cursor(self):
        x, y = self.canvas.cursor
        self.put(x, y, None if self.tool == "eraser" else self.palette.color)
        self.record()

    # --------------------------------------------------------------- state
    def say(self, message):
        self.status.config(text=message)

    def touch(self):
        if not self.dirty:
            self.dirty = True
            self.update_title()
        self.cube.request_redraw()

    def update_title(self):
        mark = " *" if self.dirty else ""
        where = os.path.basename(self.path) if self.path else "not saved yet"
        self.root.title("%s - %s (%s)%s" % (APP_NAME, self.block.name, where, mark))

    def record(self):
        self.history.record(self.block)

    def _name_changed(self, _event=None):
        self.block.name = self.name_entry.get().strip() or "new_block"
        self.update_title()

    # ------------------------------------------------------------ painting
    def toggle_more(self, open_it=None):
        """Show or hide the shape tools."""
        want = (not self._more_open) if open_it is None else bool(open_it)
        if want == self._more_open:
            return
        self._more_open = want
        self.more_chip.set_on(want)
        if want:
            self.extra_tools.pack(padx=theme.scaled(14), pady=(0, 2), after=self._tools_frame)
        else:
            self.extra_tools.pack_forget()

    def choose_tool(self, key):
        if key in EXTRA_KEYS:
            self.toggle_more(True)   # a hotkey can reach a hidden tool
        self.tool = key
        for name, chip in self._tool_buttons.items():
            chip.set_on(name == key)
        label = dict((k, l) for k, l, _h in TOOLS)[key]
        self.say("%s selected." % label)

    def mirror_cells(self, x, y):
        cells = {(x, y)}
        if self.mirror_x.get():
            cells |= {(GRID - 1 - cx, cy) for cx, cy in list(cells)}
        if self.mirror_y.get():
            cells |= {(cx, GRID - 1 - cy) for cx, cy in list(cells)}
        return cells

    def put(self, x, y, color):
        """Paint one square into every linked side."""
        for cx, cy in self.mirror_cells(x, y):
            for key in self.selected:
                if self.block.face(key).set(cx, cy, color):
                    self.strip.set_pixel(key, cx, cy, color)
                    if key == self.primary:
                        self.canvas.set_pixel(cx, cy, color)
        self.touch()

    def put_many(self, cells, color):
        for x, y in cells:
            self.put(x, y, color)

    def on_press(self, x, y):
        self.stroke_start = (x, y)
        self.last_cell = (x, y)
        if self.tool == "pencil":
            self.put(x, y, self.palette.color)
        elif self.tool == "eraser":
            self.put(x, y, None)
        elif self.tool == "fill":
            self.do_fill(x, y)
        elif self.tool == "pick":
            self.do_pick(x, y)

    def on_drag(self, x, y):
        if self.tool in ("pencil", "eraser"):
            color = None if self.tool == "eraser" else self.palette.color
            self.put_many(line_cells(self.last_cell, (x, y)), color)
            self.last_cell = (x, y)
        elif self.tool in ("line", "box", "boxfill"):
            kind = "line" if self.tool == "line" else "box"
            self.canvas.preview_shape(kind, self.stroke_start, (x, y))

    def on_release(self, x, y):
        if self.tool == "line":
            self.put_many(line_cells(self.stroke_start, (x, y)), self.palette.color)
        elif self.tool in ("box", "boxfill"):
            self.put_many(
                box_cells(self.stroke_start, (x, y), solid=self.tool == "boxfill"),
                self.palette.color,
            )
        self.canvas.clear_preview()
        self.record()

    def on_hover(self, x, y):
        if x is None:
            self.coord_label.config(text=" ")
        else:
            self.coord_label.config(text="square %d, %d" % (x + 1, y + 1))

    def do_fill(self, x, y):
        for cx, cy in self.mirror_cells(x, y):
            for key in self.selected:
                face = self.block.face(key)
                if face.flood_fill(cx, cy, self.palette.color):
                    self.strip.refresh_face(key, face)
        self.canvas.refresh(self.block.face(self.primary))
        self.touch()

    def do_pick(self, x, y):
        color = self.block.face(self.primary).get(x, y)
        if color:
            self.palette.choose(color)
            self.say("Picked up %s." % color)
        else:
            self.say("That square is see-through.")

    def move_cursor(self, dx, dy):
        x, y = self.canvas.cursor
        x = max(0, min(GRID - 1, x + dx))
        y = max(0, min(GRID - 1, y + dy))
        self.canvas.set_cursor(x, y)
        return x, y

    # --------------------------------------------------------------- faces
    def strip_clicked(self, key):
        self.select_face(key, "set")

    def select_face(self, key, mode="set"):
        if mode == "toggle":
            if key in self.selected and len(self.selected) > 1:
                self.selected.discard(key)
                if self.primary == key:
                    self.primary = next(k for k in STRIP_ORDER if k in self.selected)
            else:
                self.selected.add(key)
                self.primary = key
        else:
            self.selected = {key}
            self.primary = key
        self.after_selection()

    def apply_preset(self, keys):
        self.selected = set(keys)
        self.primary = keys[0]
        self.after_selection()
        self.say("Linked %d side%s - paint once, they all change."
                 % (len(keys), "" if len(keys) == 1 else "s"))

    def step_face(self, direction):
        index = STRIP_ORDER.index(self.primary)
        self.select_face(STRIP_ORDER[(index + direction) % len(STRIP_ORDER)])

    def cycle_preset(self):
        current = set(self.selected)
        order = [set(keys) for _label, keys in LINK_PRESETS]
        try:
            position = order.index(current)
        except ValueError:
            position = -1
        label, keys = LINK_PRESETS[(position + 1) % len(LINK_PRESETS)]
        self.apply_preset(keys)

    def after_selection(self):
        self.canvas.refresh(self.block.face(self.primary))
        self.strip.set_selection(self.selected, self.primary)
        extra = len(self.selected) - 1
        text = "Painting the %s" % FACE_LABEL[self.primary]
        if extra:
            text += "  (+ %d linked side%s)" % (extra, "" if extra == 1 else "s")
        self.face_label.config(text=text)

    def clear_face(self):
        for key in self.selected:
            self.block.face(key).clear()
            self.strip.refresh_face(key, self.block.face(key))
        self.canvas.refresh(self.block.face(self.primary))
        self.touch()
        self.record()

    def fill_face(self):
        for key in self.selected:
            self.block.face(key).fill_all(self.palette.color)
            self.strip.refresh_face(key, self.block.face(key))
        self.canvas.refresh(self.block.face(self.primary))
        self.touch()
        self.record()

    def copy_to_linked(self):
        source = self.block.face(self.primary)
        count = 0
        for key in self.selected:
            if key == self.primary:
                continue
            self.block.faces[key] = source.copy()
            self.strip.refresh_face(key, self.block.face(key))
            count += 1
        self.touch()
        self.record()
        self.say("Copied the %s onto %d other side%s."
                 % (FACE_LABEL[self.primary], count, "" if count == 1 else "s"))

    # ---------------------------------------------------------- undo, redo
    def refresh_everything(self):
        self.canvas.refresh(self.block.face(self.primary))
        self.strip.refresh_all(self.block)
        self.strip.set_selection(self.selected, self.primary)
        self.cube.set_block(self.block)
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, self.block.name)
        self.after_selection()

    def undo(self):
        if self.history.undo(self.block):
            self.refresh_everything()
            self.touch()
            self.say("Undone.")
        else:
            self.say("Nothing left to undo.")

    def redo(self):
        if self.history.redo(self.block):
            self.refresh_everything()
            self.touch()
            self.say("Redone.")
        else:
            self.say("Nothing to redo.")

    # ----------------------------------------------------------- the files
    def maybe_discard(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel(
            APP_NAME, "Save this block first?", parent=self.root
        )
        if answer is None:
            return False
        if answer:
            return self.save()
        return True

    def new_block(self):
        if not self.maybe_discard():
            return
        self.block = Block("new_block")
        self.history = History(self.block)
        self.path = None
        self.dirty = False
        self.selected = {"north"}
        self.primary = "north"
        self.refresh_everything()
        self.update_title()
        self.say("Brand new block.")

    def open_block(self):
        if not self.maybe_discard():
            return
        path = filedialog.askopenfilename(
            parent=self.root, title="Open a block", initialdir=BLOCKS_DIR,
            filetypes=[("Block Shop blocks", "*.json"), ("All files", "*.*")],
        )
        if path:
            self.load_file(path)

    def load_file(self, path):
        try:
            block = Block.load(path)
        except Exception as error:  # a broken or hand-edited file
            messagebox.showerror(APP_NAME, "Could not open that block:\n%s" % error,
                                 parent=self.root)
            return
        self.block = block
        self.history = History(self.block)
        self.path = path
        self.dirty = False
        self.primary = "north"
        self.selected = {"north"}
        self.refresh_everything()
        self.update_title()
        self.say("Opened %s." % os.path.basename(path))

    def save(self):
        if not self.path:
            return self.save_as()
        try:
            self.block.save(self.path)
        except OSError as error:
            messagebox.showerror(APP_NAME, "Could not save:\n%s" % error, parent=self.root)
            return False
        self.dirty = False
        self.update_title()
        self.say("Saved to %s." % os.path.basename(self.path))
        return True

    def save_as(self):
        path = filedialog.asksaveasfilename(
            parent=self.root, title="Save the block", initialdir=BLOCKS_DIR,
            initialfile="%s.json" % safe_name(self.block.name),
            defaultextension=".json",
            filetypes=[("Block Shop blocks", "*.json")],
        )
        if not path:
            return False
        self.path = path
        return self.save()

    def import_png(self):
        path = filedialog.askopenfilename(
            parent=self.root, title="Bring in a PNG",
            filetypes=[("PNG pictures", "*.png"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            face = pngio.read_face(path)
        except Exception as error:
            messagebox.showerror(APP_NAME, "Could not read that PNG:\n%s" % error,
                                 parent=self.root)
            return
        self.use_face_everywhere(face)
        self.say("Brought in %s." % os.path.basename(path))

    def use_face_everywhere(self, face):
        for key in self.selected:
            self.block.faces[key] = face.copy()
            self.strip.refresh_face(key, self.block.face(key))
        self.canvas.refresh(self.block.face(self.primary))
        self.touch()
        self.record()

    def start_from_texture(self):
        TexturePicker(self.root, self)

    def export_pngs(self):
        folder = filedialog.askdirectory(parent=self.root,
                                         title="Where should the six PNGs go?")
        if not folder:
            return
        try:
            written = mcexport.export_face_pngs(self.block, folder)
        except OSError as error:
            messagebox.showerror(APP_NAME, "Could not write them:\n%s" % error,
                                 parent=self.root)
            return
        self.say("Wrote %d PNGs into %s." % (len(written), folder))

    def export_pack(self):
        PackDialog(self.root, self)

    def edit_attributes(self):
        AttributesDialog(self.root, self)

    # ------------------------------------------------------------ gamepad
    def toggle_controller(self):
        if self.controller_on.get():
            self.controller.start()
            self.say("Controller turned on.")
        else:
            self.controller.stop()
            self.pad_status.config(text="Controller off")
            self.say("Controller turned off.")

    def setup_controller(self):
        ControllerDialog(self.root, self)

    def _pad_tick(self):
        try:
            if self.controller.running:
                events = self.controller.drain()
                if self.pad_capture is not None:
                    for event in events:
                        self.pad_capture(event)
                else:
                    pressed, released = self.pad_state.handle(events)
                    for action in pressed:
                        self.pad_action(action)
                    for action in released:
                        if action in ("paint", "erase"):
                            self.record()
                    dx, dy = self.pad_state.step()
                    if dx or dy:
                        x, y = self.move_cursor(dx, dy)
                        if self.pad_state.holding("paint"):
                            self.put(x, y, self.palette.color)
                        elif self.pad_state.holding("erase"):
                            self.put(x, y, None)
                    yaw = self.pad_state.axis("orbit_yaw")
                    pitch = self.pad_state.axis("orbit_pitch")
                    if yaw or pitch:
                        self.cube.nudge(yaw * 4.0, pitch * 3.0)
                self.pad_status.config(text=self.controller.status)
        except Exception:
            pass  # a gamepad must never take the whole app down
        self.root.after(30, self._pad_tick)

    def pad_action(self, action):
        x, y = self.canvas.cursor
        if action == "paint":
            self.put(x, y, self.palette.color)
        elif action == "erase":
            self.put(x, y, None)
        elif action == "fill":
            self.do_fill(x, y)
            self.record()
        elif action == "pick":
            self.do_pick(x, y)
        elif action == "next_color":
            self.palette.step(1)
        elif action == "prev_color":
            self.palette.step(-1)
        elif action == "next_face":
            self.step_face(1)
        elif action == "prev_face":
            self.step_face(-1)
        elif action == "toggle_face":
            self.cycle_preset()
        elif action == "undo":
            self.undo()
        elif action == "redo":
            self.redo()
        elif action == "save":
            self.save()
        elif action == "reset_view":
            self.cube.reset_view()
        elif action == "spin":
            self.cube.toggle_spin()

    # --------------------------------------------------------------- help
    def show_help(self):
        HelpDialog(self.root)

    def show_about(self):
        messagebox.showinfo(
            APP_NAME,
            "%s  -  %s\nversion %s\n\n"
            "Paint the six sides of a Minecraft block, watch it turn in 3-D,\n"
            "then send it into the game as a resource pack.\n\n"
            "Built with nothing but Python's own standard library."
            % (APP_NAME, APP_SUBTITLE, __version__),
            parent=self.root,
        )

    # -- background music -------------------------------------------------
    def _music_begin(self):
        """Start playing, and say so only if it could not."""
        if not self.music.start():
            self.music_on.set(False)
            self.say(self.music.why_unavailable())

    def change_music_volume(self):
        """Sound -> How loud. Heard on the next clip, which starts now."""
        level = self.music_volume.get()
        self.music.set_volume(level)
        tunes.save_preference(self.music_on.get(), volume=level)
        for label, value in MUSIC_LEVELS:
            if abs(value - level) < 1e-6:
                self.say("Music volume: %s." % label.lower())
                break

    def toggle_music(self):
        """Menu -> Sound -> Background music."""
        if self.music_on.get():
            if not self.music.available():
                self.music_on.set(False)
                self.say(self.music.why_unavailable())
                return
            self._music_begin()
            if self.music_on.get():
                self.say("Music on. It makes up a new piece as it goes.")
        else:
            self.music.stop()
            self.say("Music off.")
        tunes.save_preference(self.music_on.get(), volume=self.music_volume.get())

    def quit(self):
        if not self.maybe_discard():
            return
        self.controller.stop()
        self.music.stop()
        self.root.destroy()


# ===========================================================================
# dialogs
# ===========================================================================
class Dialog(tk.Toplevel):
    """A small modal window with the shop's colours."""

    def __init__(self, master, title, width=None, height=None):
        super().__init__(master, bg=theme.PAPER)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        if width and height:
            self.geometry("%dx%d" % (width, height))
        self.body = tk.Frame(self, bg=theme.PAPER)
        self.body.pack(fill="both", expand=True, padx=theme.scaled(16), pady=theme.scaled(14))

    def centre_on_parent(self):
        """Open over the middle of the main window, not in a corner."""
        self.update_idletasks()
        parent = self.master
        try:
            x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 3
            self.geometry("+%d+%d" % (max(0, x), max(0, y)))
        except tk.TclError:
            pass

    def finish(self):
        self.centre_on_parent()
        self.grab_set()
        self.focus_set()

    def head(self, text, note=None):
        tk.Label(self.body, text=text, font=(theme.FONT, 15, "bold"),
                 bg=theme.PAPER, fg=theme.INK, anchor="w").pack(fill="x")
        if note:
            tk.Label(self.body, text=note, font=theme.F_SMALL, bg=theme.PAPER,
                     fg=theme.INK_SOFT, anchor="w", justify="left",
                     wraplength=480).pack(fill="x", pady=(2, theme.scaled(10)))


class AttributesDialog(Dialog):
    """The block's details - mostly groundwork for the mod stage later."""

    def __init__(self, master, app):
        super().__init__(master, "Block details")
        self.app = app
        attributes = app.block.attributes
        self.head("Block details",
                  "The name and the block it replaces are used when you put it in "
                  "Minecraft. The rest is saved with the block, ready for when this "
                  "becomes a proper Fabric mod.")

        form = tk.Frame(self.body, bg=theme.PAPER)
        form.pack(fill="x")

        def row(index, label):
            tk.Label(form, text=label, font=theme.F_BODY, bg=theme.PAPER,
                     fg=theme.INK, anchor="w").grid(row=index, column=0,
                                                    sticky="w", pady=theme.scaled(5), padx=(0, theme.scaled(10)))

        row(0, "Show-off name")
        self.display = tk.Entry(form, font=theme.F_BODY, width=32, bg=theme.PAPER,
                                relief="flat", highlightthickness=1,
                                highlightbackground=theme.PANEL_EDGE)
        self.display.insert(0, attributes.get("display_name", ""))
        self.display.grid(row=0, column=1, sticky="ew")

        row(1, "Takes over the block")
        self.target = ttk.Combobox(form, values=[
            "%s  -  %s" % (ident, label) for ident, label, _see in mcexport.TARGET_BLOCKS
        ], width=34, state="readonly")
        current = attributes.get("target_block", "white_wool")
        ids = list(mcexport.TARGET_IDS)
        self.target.current(ids.index(current) if current in ids else 0)
        self.target.grid(row=1, column=1, sticky="ew")

        row(2, "Glow (0-15)")
        self.light = tk.Spinbox(form, from_=0, to=15, width=5, font=theme.F_BODY,
                                relief="flat", highlightthickness=1,
                                highlightbackground=theme.PANEL_EDGE)
        self.light.delete(0, "end")
        self.light.insert(0, str(attributes.get("light_level", 0)))
        self.light.grid(row=2, column=1, sticky="w")

        self.see_through = tk.BooleanVar(value=bool(attributes.get("see_through")))
        tk.Checkbutton(form, text="Has see-through bits", variable=self.see_through,
                       font=theme.F_BODY, bg=theme.PAPER, fg=theme.INK,
                       activebackground=theme.PAPER, selectcolor=theme.PAPER,
                       highlightthickness=0).grid(row=3, column=1, sticky="w", pady=theme.scaled(4))

        row(4, "Notes")
        self.notes = tk.Text(form, width=36, height=4, font=theme.F_BODY,
                             bg=theme.PAPER, relief="flat", highlightthickness=1,
                             highlightbackground=theme.PANEL_EDGE, wrap="word")
        self.notes.insert("1.0", attributes.get("notes", ""))
        self.notes.grid(row=4, column=1, sticky="ew", pady=theme.scaled(4))
        form.columnconfigure(1, weight=1)

        buttons = tk.Frame(self.body, bg=theme.PAPER)
        buttons.pack(fill="x", pady=(theme.scaled(14), 0))
        theme.button(buttons, "Keep it", self.keep, kind="go").pack(side="right")
        theme.button(buttons, "Never mind", self.destroy).pack(side="right", padx=theme.scaled(6))
        self.finish()

    def keep(self):
        try:
            light = max(0, min(15, int(self.light.get())))
        except ValueError:
            light = 0
        self.app.block.attributes.update({
            "display_name": self.display.get().strip(),
            "target_block": mcexport.TARGET_IDS[self.target.current()],
            "light_level": light,
            "see_through": self.see_through.get(),
            "notes": self.notes.get("1.0", "end").strip(),
        })
        self.app.touch()
        self.app.say("Block details saved.")
        self.destroy()


class PackDialog(Dialog):
    """Build the resource pack and drop it straight into .minecraft."""

    def __init__(self, master, app):
        super().__init__(master, "Put it in Minecraft")
        self.app = app
        block = app.block
        self.head(
            "Put it in Minecraft",
            "This makes a resource pack: Minecraft keeps all its own blocks, but the "
            "one you choose below wears your painting instead. No mods needed.",
        )

        form = tk.Frame(self.body, bg=theme.PAPER)
        form.pack(fill="x")

        tk.Label(form, text="Which block should wear it?", font=theme.F_BODY,
                 bg=theme.PAPER, fg=theme.INK, anchor="w").grid(
            row=0, column=0, sticky="w", pady=theme.scaled(6), padx=(0, theme.scaled(10)))
        self.target = ttk.Combobox(form, values=[
            label for _ident, label, _see in mcexport.TARGET_BLOCKS
        ], width=34, state="readonly")
        current = block.attributes.get("target_block", "white_wool")
        ids = list(mcexport.TARGET_IDS)
        self.target.current(ids.index(current) if current in ids else 0)
        self.target.grid(row=0, column=1, sticky="ew")

        tk.Label(form, text="Made for", font=theme.F_BODY, bg=theme.PAPER,
                 fg=theme.INK, anchor="w").grid(row=1, column=0, sticky="w",
                                                pady=theme.scaled(6), padx=(0, theme.scaled(10)))
        self.version = ttk.Combobox(
            form,
            values=["Every recent version (best choice)"]
            + [label for label, _fmt in mcexport.PACK_FORMATS],
            width=34, state="readonly",
        )
        self.version.current(0)
        self.version.grid(row=1, column=1, sticky="ew")
        form.columnconfigure(1, weight=1)

        self.keep_alpha = tk.BooleanVar(value=bool(block.attributes.get("see_through")))
        tk.Checkbutton(
            self.body, text="Keep the see-through squares see-through",
            variable=self.keep_alpha, font=theme.F_BODY, bg=theme.PAPER,
            fg=theme.INK, activebackground=theme.PAPER, selectcolor=theme.PAPER,
            highlightthickness=0, anchor="w",
        ).pack(fill="x", pady=(theme.scaled(10), 0))
        tk.Label(self.body,
                 text="Leave this off and empty squares are filled in white instead.",
                 font=theme.F_SMALL, bg=theme.PAPER, fg=theme.INK_SOFT,
                 anchor="w").pack(fill="x")

        where = tk.Frame(self.body, bg=theme.PAPER)
        where.pack(fill="x", pady=(theme.scaled(12), 0))
        tk.Label(where, text="Save the pack to", font=theme.F_BODY, bg=theme.PAPER,
                 fg=theme.INK, anchor="w").pack(anchor="w")
        self.destination = tk.Entry(where, font=theme.F_SMALL, bg=theme.PAPER,
                                    relief="flat", highlightthickness=1,
                                    highlightbackground=theme.PANEL_EDGE)
        self.destination.pack(fill="x", pady=(2, 0))
        self.destination.insert(0, os.path.join(
            mcexport.default_resourcepacks_dir(),
            "jackcraft_%s.zip" % safe_name(block.name),
        ))
        theme.button(where, "Somewhere else...", self.browse).pack(anchor="e", pady=theme.scaled(4))

        buttons = tk.Frame(self.body, bg=theme.PAPER)
        buttons.pack(fill="x", pady=(theme.scaled(10), 0))
        theme.button(buttons, "Make the pack", self.make, kind="accent").pack(side="right")
        theme.button(buttons, "Never mind", self.destroy).pack(side="right", padx=theme.scaled(6))
        self.finish()

    def browse(self):
        path = filedialog.asksaveasfilename(
            parent=self, title="Save the resource pack",
            initialfile=os.path.basename(self.destination.get()),
            defaultextension=".zip", filetypes=[("Resource pack", "*.zip")],
        )
        if path:
            self.destination.delete(0, "end")
            self.destination.insert(0, path)

    def make(self):
        target = mcexport.TARGET_IDS[self.target.current()]
        index = self.version.current()
        exact = None if index == 0 else mcexport.PACK_FORMATS[index - 1][1]
        destination = self.destination.get().strip()
        if not destination:
            return
        try:
            mcexport.build_resource_pack(
                self.app.block, destination, target_block=target,
                exact_format=exact, wide_range=index == 0,
                fill_color=None if self.keep_alpha.get() else "#ffffff",
            )
        except Exception as error:
            messagebox.showerror(APP_NAME, "Could not build the pack:\n%s" % error,
                                 parent=self)
            return
        self.app.block.attributes["target_block"] = target
        label = dict((i, l) for i, l, _s in mcexport.TARGET_BLOCKS)[target]
        self.destroy()
        messagebox.showinfo(
            APP_NAME,
            "Done.\n\nIn Minecraft: Options -> Resource Packs, and move\n"
            "\"JackCraft - %s\" over to the right.\n\n"
            "Then place a %s and look at it.\n\nPack saved as:\n%s"
            % (self.app.block.attributes.get("display_name") or self.app.block.name,
               label, destination),
            parent=self.app.root,
        )
        self.app.say("Resource pack built: %s" % os.path.basename(destination))


class TexturePicker(Dialog):
    """Borrow a real block texture out of the installed Minecraft."""

    def __init__(self, master, app):
        super().__init__(master, "Start from a Minecraft texture")
        self.app = app
        self.head("Start from a Minecraft texture",
                  "These come straight out of the Minecraft you have installed. "
                  "Pick one and it lands on every linked side, ready to paint over.")

        self.jars = mcassets.find_version_jars()
        if not self.jars:
            tk.Label(self.body,
                     text="No Minecraft version with its files downloaded was found\n"
                          "in your .minecraft folder. Run the game once first.",
                     font=theme.F_BODY, bg=theme.PAPER, fg=theme.INK,
                     justify="left").pack(anchor="w")
            theme.button(self.body, "Close", self.destroy).pack(anchor="e", pady=theme.scaled(10))
            self.finish()
            return

        top = tk.Frame(self.body, bg=theme.PAPER)
        top.pack(fill="x")
        tk.Label(top, text="Version", font=theme.F_BODY, bg=theme.PAPER,
                 fg=theme.INK).pack(side="left")
        self.version = ttk.Combobox(top, values=[name for name, _path in self.jars],
                                    width=24, state="readonly")
        self.version.current(0)
        self.version.pack(side="left", padx=theme.scaled(8))
        self.version.bind("<<ComboboxSelected>>", lambda _e: self.reload())

        tk.Label(top, text="Search", font=theme.F_BODY, bg=theme.PAPER,
                 fg=theme.INK).pack(side="left", padx=(theme.scaled(12), theme.scaled(4)))
        self.search = tk.Entry(top, font=theme.F_BODY, width=16, bg=theme.PAPER,
                               relief="flat", highlightthickness=1,
                               highlightbackground=theme.PANEL_EDGE)
        self.search.pack(side="left")
        self.search.bind("<KeyRelease>", lambda _e: self.refilter())

        middle = tk.Frame(self.body, bg=theme.PAPER)
        middle.pack(fill="both", expand=True, pady=theme.scaled(10))
        self.listbox = tk.Listbox(middle, width=34, height=14, font=theme.F_MONO,
                                  bg=theme.PAPER, relief="flat", highlightthickness=1,
                                  highlightbackground=theme.PANEL_EDGE,
                                  activestyle="none")
        self.listbox.pack(side="left", fill="y")
        scroll = tk.Scrollbar(middle, command=self.listbox.yview)
        scroll.pack(side="left", fill="y")
        self.listbox.config(yscrollcommand=scroll.set)
        self.listbox.bind("<<ListboxSelect>>", lambda _e: self.preview())
        self.listbox.bind("<Double-Button-1>", lambda _e: self.use_it())

        self.preview_canvas = tk.Canvas(middle, width=160, height=160,
                                        bg=theme.CHECKER_A, highlightthickness=1,
                                        highlightbackground=theme.PANEL_EDGE)
        self.preview_canvas.pack(side="left", padx=theme.scaled(14))
        self._preview_ids = []
        cell = 10
        for y in range(GRID):
            for x in range(GRID):
                self._preview_ids.append(self.preview_canvas.create_rectangle(
                    x * cell, y * cell, (x + 1) * cell, (y + 1) * cell,
                    fill="", outline=""))

        buttons = tk.Frame(self.body, bg=theme.PAPER)
        buttons.pack(fill="x")
        theme.button(buttons, "Use this one", self.use_it, kind="go").pack(side="right")
        theme.button(buttons, "Never mind", self.destroy).pack(side="right", padx=theme.scaled(6))

        self.names = []
        self.shown = []
        self.face = None
        self.reload()
        self.finish()

    def jar_path(self):
        return self.jars[self.version.current()][1]

    def reload(self):
        try:
            self.names = mcassets.list_block_textures(self.jar_path())
        except Exception as error:
            messagebox.showerror(APP_NAME, "Could not read that version:\n%s" % error,
                                 parent=self)
            self.names = []
        self.refilter()

    def refilter(self):
        needle = self.search.get().strip().lower()
        self.shown = [n for n in self.names if needle in n] if needle else list(self.names)
        self.listbox.delete(0, "end")
        for name in self.shown[:1500]:
            self.listbox.insert("end", name)

    def current_name(self):
        selection = self.listbox.curselection()
        if not selection:
            return None
        return self.shown[selection[0]]

    def preview(self):
        name = self.current_name()
        if not name:
            return
        try:
            self.face = mcassets.read_block_texture(self.jar_path(), name)
        except Exception:
            self.face = None
            return
        for index, color in enumerate(self.face.pixels):
            self.preview_canvas.itemconfig(self._preview_ids[index], fill=color or "")

    def use_it(self):
        if self.face is None:
            self.preview()
        if self.face is None:
            return
        self.app.use_face_everywhere(self.face)
        name = self.current_name() or "a texture"
        self.app.say("Started from the Minecraft texture '%s'." % name)
        self.destroy()


class ControllerDialog(Dialog):
    """Teach the app which button is which - kernels do not agree on this."""

    def __init__(self, master, app):
        super().__init__(master, "Set up the controller")
        self.app = app
        self.learning = None
        self.head("Set up the controller",
                  "Press any button to see its number. To change a job, press Learn "
                  "next to it and then press the button you want.")

        running = app.controller.running
        status = app.controller.status if running else (
            "The controller is switched off - turn it on in the Controller menu"
        )
        self.status_label = tk.Label(
            self.body, text=status, font=theme.F_BODY, bg=theme.PAPER,
            fg=theme.SELECT if running else theme.INK_SOFT, anchor="w",
        )
        self.status_label.pack(fill="x")
        self.raw_label = tk.Label(self.body, text="(waiting for a button)",
                                  font=theme.F_MONO, bg=theme.PAPER,
                                  fg=theme.INK_SOFT, anchor="w")
        self.raw_label.pack(fill="x", pady=(2, theme.scaled(10)))

        table = tk.Frame(self.body, bg=theme.PAPER)
        table.pack(fill="both", expand=True)
        self.value_labels = {}
        for index, (action, label) in enumerate(pad.ACTIONS):
            tk.Label(table, text=label, font=theme.F_BODY, bg=theme.PAPER,
                     fg=theme.INK, anchor="w").grid(row=index, column=0, sticky="w",
                                                    padx=(0, theme.scaled(12)), pady=1)
            value = tk.Label(table, text="-", font=theme.F_MONO, bg=theme.PAPER,
                             fg=theme.INK_SOFT, width=10, anchor="w")
            value.grid(row=index, column=1, sticky="w")
            self.value_labels[action] = value
            theme.button(table, "Learn", lambda a=action: self.learn(a),
                         padx=theme.scaled(6), pady=2).grid(row=index, column=2, padx=theme.scaled(4), pady=1)

        buttons = tk.Frame(self.body, bg=theme.PAPER)
        buttons.pack(fill="x", pady=(theme.scaled(12), 0))
        theme.button(buttons, "Save it", self.save_mapping, kind="go").pack(side="right")
        theme.button(buttons, "Back to normal", self.reset).pack(side="right", padx=theme.scaled(6))
        theme.button(buttons, "Close", self.close).pack(side="right")

        self.refresh_values()
        app.pad_capture = self.saw_event
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.finish()

    def refresh_values(self):
        mapping = self.app.mapping
        for action, _label in pad.ACTIONS:
            numbers = [k for k, v in mapping.buttons.items() if v == action]
            text = ("button %s" % numbers[0]) if numbers else "-"
            if self.learning == action:
                text = "press one..."
            self.value_labels[action].config(
                text=text,
                fg=theme.FOIL_DEEP if self.learning == action else theme.INK_SOFT,
            )

    def learn(self, action):
        self.learning = action
        self.refresh_values()

    def saw_event(self, event):
        kind, number, value = event
        if kind == "button":
            self.raw_label.config(text="button %d %s" % (number, "down" if value else "up"))
            if value and self.learning:
                self.app.mapping.assign_button(number, self.learning)
                self.learning = None
                self.refresh_values()
        else:
            if abs(value) > 0.5:
                self.raw_label.config(text="stick %d at %+.2f" % (number, value))

    def save_mapping(self):
        if self.app.mapping.save():
            self.app.say("Controller setup saved.")
        else:
            messagebox.showwarning(APP_NAME, "Could not write the settings file.",
                                   parent=self)
        self.close()

    def reset(self):
        self.app.mapping.reset()
        self.learning = None
        self.refresh_values()

    def close(self):
        self.app.pad_capture = None
        self.destroy()


HELP_TEXT = """\
PAINTING
  Click and drag on the big grid. Every square is one Minecraft pixel,
  so what you draw is exactly what the game shows.

  Pencil (p)       draw
  Rub out (e)      make squares see-through
  Fill (f)         flood an area with the colour
  Pick colour (i)  copy a colour that is already there
  The three shape tools sit behind the "More" button:
  Line (l)         drag for a straight line
  Box (b)          drag for an outline
  Solid box (n)    drag for a filled rectangle
  Their keyboard letters still work, and open the drawer for you.

  [ and ]  step through the colours
  g        hide or show the grid
  Ctrl+Z   undo      Ctrl+Y  redo

THE SIX SIDES
  The row along the bottom is the block unfolded. Click a side to paint
  it. Right-click a side to link it: anything you paint goes to every
  linked side at once, which is how a grass-style block works.

  Grass block recipe:
    1. Press "Four sides" and paint the dirt-with-grass-edge sides.
    2. Click "Top" on its own and paint the grass.
    3. Click "Bottom" on its own and paint the dirt.

  1 to 6 jump between sides. "Copy this side onto the linked ones"
  stamps what you just drew onto the rest.

THE 3-D BLOCK
  Drag it to turn it. Scroll to zoom. "Spin it" makes it rotate by itself.
  The sides are shaded the same way Minecraft shades them.

MUSIC
  Sound -> Background music turns on quiet music for painting to.
  The app makes it up itself, a new piece each time, so it never
  repeats. Sound -> How loud sets the level. It remembers both.

A PRO CONTROLLER
  Plug one in, or pair it over Bluetooth, and it just works.
    Left stick / d-pad   move around the grid
    A                    paint (hold it and move to draw)
    B                    rub out
    Y                    fill        X   pick up a colour
    L / R                change colour
    ZL / ZR              move to another side
    Left stick click     step through the link presets
    Right stick          turn the 3-D block
    Minus / Plus         undo / save

  Button numbers differ between Linux kernels, so if a button does the
  wrong thing open Controller -> Set up the controller, press Learn, and
  press the button you want.

INTO MINECRAFT
  "Put it in Minecraft" writes a resource pack into your .minecraft
  folder. Pick which existing block should wear your painting - the game
  keeps everything else as it was. Then in Minecraft go to
  Options -> Resource Packs and switch it on.

  Blocks that the game tints green (grass, leaves) are deliberately
  missing from the list, because the tint would ruin your colours.
"""


class HelpDialog(Dialog):
    def __init__(self, master):
        super().__init__(master, "How to use it")
        self.head("How to use Jack's Block Shop")
        frame = tk.Frame(self.body, bg=theme.PAPER)
        frame.pack(fill="both", expand=True)
        text = tk.Text(frame, width=74, height=30, font=theme.F_MONO,
                       bg=theme.PAPER, fg=theme.INK, relief="flat", wrap="none",
                       highlightthickness=1, highlightbackground=theme.PANEL_EDGE)
        text.pack(side="left", fill="both", expand=True)
        scroll = tk.Scrollbar(frame, command=text.yview)
        scroll.pack(side="left", fill="y")
        text.config(yscrollcommand=scroll.set)
        text.insert("1.0", HELP_TEXT)
        text.config(state="disabled")
        theme.button(self.body, "Got it", self.destroy).pack(anchor="e", pady=(theme.scaled(10), 0))
        self.finish()


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="%s - %s" % (APP_NAME, APP_SUBTITLE))
    parser.add_argument("block", nargs="?", help="a saved block to open")
    parser.add_argument("--no-controller", action="store_true",
                        help="do not look for a gamepad")
    args = parser.parse_args(argv)

    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.0)
    except tk.TclError:
        pass
    BlockShop(root, open_path=args.block, use_controller=not args.no_controller)
    root.mainloop()
