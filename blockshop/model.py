"""The block itself: six faces of 16x16 pixels, plus undo history.

Nothing in this file knows about tkinter, so it can be tested on its own.
"""

from __future__ import annotations

import json
import os
import re

GRID = 16
NPIX = GRID * GRID

# Minecraft's own names for the six sides of a block.
FACES = ("up", "down", "north", "south", "east", "west")

# Friendlier names for the buttons in the app.
FACE_LABEL = {
    "up": "Top",
    "down": "Bottom",
    "north": "Front",
    "south": "Back",
    "east": "Right",
    "west": "Left",
}

# Left-to-right order of the face strip under the paint canvas.
STRIP_ORDER = ("up", "north", "east", "south", "west", "down")

# One-click selections. Painting applies to every selected face at once, so
# a grass-style block is: paint "Four sides", then "Top", then "Bottom".
LINK_PRESETS = (
    ("All six", FACES),
    ("Four sides", ("north", "south", "east", "west")),
    ("Top + bottom", ("up", "down")),
    ("Top only", ("up",)),
    ("Bottom only", ("down",)),
)

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

DEFAULT_ATTRIBUTES = {
    "display_name": "",
    "target_block": "white_wool",
    "light_level": 0,
    "see_through": False,
    "notes": "",
}


def is_color(value) -> bool:
    """True for '#rrggbb'. None means a transparent pixel."""
    return isinstance(value, str) and bool(HEX_RE.match(value))


def hex_to_rgb(color: str):
    color = color.lstrip("#")
    return (int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16))


def rgb_to_hex(r: int, g: int, b: int) -> str:
    clamp = lambda v: 0 if v < 0 else (255 if v > 255 else int(v))
    return "#%02x%02x%02x" % (clamp(r), clamp(g), clamp(b))


def shade(color: str, factor: float) -> str:
    """Darken (factor < 1) a colour, the way Minecraft shades block sides."""
    r, g, b = hex_to_rgb(color)
    return rgb_to_hex(r * factor, g * factor, b * factor)


class Face:
    """One 16x16 side of the block. Pixels are '#rrggbb' or None."""

    __slots__ = ("pixels",)

    def __init__(self, pixels=None):
        if pixels is None:
            self.pixels = [None] * NPIX
        else:
            pixels = list(pixels)
            if len(pixels) != NPIX:
                raise ValueError("a face needs exactly %d pixels" % NPIX)
            self.pixels = pixels

    # -- single pixels ----------------------------------------------------
    def get(self, x: int, y: int):
        return self.pixels[y * GRID + x]

    def set(self, x: int, y: int, color) -> bool:
        """Returns True if the pixel actually changed."""
        i = y * GRID + x
        if self.pixels[i] == color:
            return False
        self.pixels[i] = color
        return True

    # -- whole face -------------------------------------------------------
    def clear(self):
        self.pixels = [None] * NPIX

    def fill_all(self, color):
        self.pixels = [color] * NPIX

    def copy(self) -> "Face":
        return Face(self.pixels)

    def is_blank(self) -> bool:
        return all(p is None for p in self.pixels)

    def flood_fill(self, x: int, y: int, color):
        """Paint-bucket. Returns the number of pixels changed."""
        target = self.get(x, y)
        if target == color:
            return 0
        stack = [(x, y)]
        changed = 0
        seen = set()
        while stack:
            cx, cy = stack.pop()
            if (cx, cy) in seen:
                continue
            seen.add((cx, cy))
            if not (0 <= cx < GRID and 0 <= cy < GRID):
                continue
            if self.get(cx, cy) != target:
                continue
            self.pixels[cy * GRID + cx] = color
            changed += 1
            stack.extend(((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)))
        return changed

    # -- saving -----------------------------------------------------------
    def to_rows(self):
        """16 rows of 16 values - easier to read in the saved file."""
        return [self.pixels[y * GRID:(y + 1) * GRID] for y in range(GRID)]

    @classmethod
    def from_rows(cls, rows):
        pixels = []
        for row in rows:
            for value in row:
                pixels.append(value if is_color(value) else None)
        if len(pixels) != NPIX:
            raise ValueError("face data is the wrong size")
        return cls(pixels)


class Block:
    """A named block with six faces and a bag of attributes for later."""

    def __init__(self, name="new_block"):
        self.name = name
        self.faces = {key: Face() for key in FACES}
        self.attributes = dict(DEFAULT_ATTRIBUTES)

    def face(self, key: str) -> Face:
        return self.faces[key]

    # -- undo snapshots ---------------------------------------------------
    def snapshot(self):
        return tuple(tuple(self.faces[key].pixels) for key in FACES)

    def restore(self, snap):
        for key, pixels in zip(FACES, snap):
            self.faces[key].pixels = list(pixels)

    # -- saving -----------------------------------------------------------
    def to_dict(self):
        return {
            "format": 1,
            "app": "Jack's Block Shop",
            "name": self.name,
            "attributes": dict(self.attributes),
            "faces": {key: self.faces[key].to_rows() for key in FACES},
        }

    @classmethod
    def from_dict(cls, data):
        block = cls(str(data.get("name") or "new_block"))
        attributes = dict(DEFAULT_ATTRIBUTES)
        incoming = data.get("attributes")
        if isinstance(incoming, dict):
            for key in DEFAULT_ATTRIBUTES:
                if key in incoming:
                    attributes[key] = incoming[key]
        block.attributes = attributes
        faces = data.get("faces") or {}
        for key in FACES:
            if key in faces:
                block.faces[key] = Face.from_rows(faces[key])
        return block

    def save(self, path: str):
        folder = os.path.dirname(os.path.abspath(path))
        if folder and not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=1)
            handle.write("\n")

    @classmethod
    def load(cls, path: str) -> "Block":
        with open(path, encoding="utf-8") as handle:
            return cls.from_dict(json.load(handle))


class History:
    """Plain snapshot-based undo. Simple beats clever here."""

    def __init__(self, block: Block, limit: int = 150):
        self.limit = limit
        self.past = []
        self.future = []
        self.current = block.snapshot()

    def record(self, block: Block) -> bool:
        """Call after a change. Returns True if anything was recorded."""
        snap = block.snapshot()
        if snap == self.current:
            return False
        self.past.append(self.current)
        if len(self.past) > self.limit:
            self.past.pop(0)
        self.current = snap
        self.future.clear()
        return True

    def reset(self, block: Block):
        self.past.clear()
        self.future.clear()
        self.current = block.snapshot()

    @property
    def can_undo(self) -> bool:
        return bool(self.past)

    @property
    def can_redo(self) -> bool:
        return bool(self.future)

    def undo(self, block: Block) -> bool:
        if not self.past:
            return False
        self.future.append(self.current)
        self.current = self.past.pop()
        block.restore(self.current)
        return True

    def redo(self, block: Block) -> bool:
        if not self.future:
            return False
        self.past.append(self.current)
        self.current = self.future.pop()
        block.restore(self.current)
        return True


def line_cells(start, end):
    """Every square along a line - plain Bresenham."""
    x0, y0 = start
    x1, y1 = end
    cells = []
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    sx = 1 if x1 >= x0 else -1
    sy = 1 if y1 >= y0 else -1
    err = dx - dy
    while True:
        cells.append((x0, y0))
        if x0 == x1 and y0 == y1:
            return cells
        err2 = err * 2
        if err2 > -dy:
            err -= dy
            x0 += sx
        if err2 < dx:
            err += dx
            y0 += sy


def box_cells(start, end, solid=False):
    x0, y0 = start
    x1, y1 = end
    left, right = min(x0, x1), max(x0, x1)
    top, bottom = min(y0, y1), max(y0, y1)
    cells = []
    for y in range(top, bottom + 1):
        for x in range(left, right + 1):
            edge = x in (left, right) or y in (top, bottom)
            if solid or edge:
                cells.append((x, y))
    return cells


def safe_name(text: str, fallback: str = "block") -> str:
    """Turn a typed name into something safe for a file and for Minecraft."""
    text = (text or "").strip().lower().replace(" ", "_").replace("-", "_")
    text = re.sub(r"[^a-z0-9_]", "", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text or fallback
