"""Peeking inside the installed Minecraft to borrow its block textures.

A Minecraft version folder holds a .jar, which is just a zip, and the block
textures sit inside it as plain 16x16 PNGs. That means Jack can open a real
block, paint on top of it, and send it back to the game.
"""

from __future__ import annotations

import glob
import io
import os
import zipfile

from . import pngio
from .model import GRID, Face

TEXTURE_PREFIX = "assets/minecraft/textures/block/"


def minecraft_dir() -> str:
    return os.path.join(os.path.expanduser("~"), ".minecraft")


def find_version_jars():
    """Installed versions, newest file first: [(label, jar_path), ...]."""
    pattern = os.path.join(minecraft_dir(), "versions", "*", "*.jar")
    found = []
    for path in glob.glob(pattern):
        folder = os.path.basename(os.path.dirname(path))
        stem = os.path.splitext(os.path.basename(path))[0]
        if stem != folder:
            continue  # skip loader jars that sit beside the real one
        try:
            stamp = os.path.getmtime(path)
        except OSError:
            continue
        found.append((stamp, folder, path))
    found.sort(reverse=True)
    return [(folder, path) for _stamp, folder, path in found]


def list_block_textures(jar_path: str):
    """Names of the 16x16 block textures inside a version jar."""
    names = []
    with zipfile.ZipFile(jar_path) as jar:
        for item in jar.namelist():
            if not item.startswith(TEXTURE_PREFIX) or not item.endswith(".png"):
                continue
            name = item[len(TEXTURE_PREFIX):-4]
            if "/" in name:
                continue
            names.append(name)
    return sorted(names)


def read_block_texture(jar_path: str, name: str) -> Face:
    """Pull one texture out of the jar as a 16x16 face."""
    with zipfile.ZipFile(jar_path) as jar:
        data = jar.read("%s%s.png" % (TEXTURE_PREFIX, name))
    # pngio reads from a path, so stage the bytes in a temp file-like way.
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
        handle.write(data)
        temp = handle.name
    try:
        return pngio.read_face(temp)
    finally:
        try:
            os.unlink(temp)
        except OSError:
            pass
