"""Turning a painted block into something Minecraft can actually show.

Java Edition can retexture a block it already has using a resource pack -
no mods needed. That is what this module builds. Giving the game a brand new
block (with its own name and behaviour) needs a Fabric mod, which is the next
chapter of this project rather than part of it.
"""

from __future__ import annotations

import datetime
import json
import os
import zipfile

from . import pngio
from .model import FACES, Face, safe_name

# Resource pack format numbers, newest first. Minecraft moved to year-based
# version numbers at 26.1. Snapshot numbers move around, so the ranges below
# are what the app offers and the number can be typed by hand if needed.
PACK_FORMATS = (
    ("Minecraft 26.4 (snapshot)", (103, 0)),
    ("Minecraft 26.3", (97, 1)),
    ("Minecraft 26.2", (88, 0)),
    ("Minecraft 26.1", (84, 0)),
    ("Minecraft 1.21.11", (75, 0)),
    ("Minecraft 1.21.9 - 1.21.10", (69, 0)),
)
DEFAULT_FORMAT = (97, 1)          # 26.3
# Claiming a wide range keeps Minecraft from nagging that the pack was made
# for another version. Plain textures and a cube model really are compatible
# across all of these.
WIDE_MIN = (69, 0)
WIDE_MAX = (130, 0)

# Blocks that are safe to take over: a plain full cube, one model file named
# after the block, and no biome tinting. Grass and leaves are deliberately
# absent - the game tints those green no matter what you paint.
TARGET_BLOCKS = (
    ("white_wool", "White Wool", False),
    ("white_concrete", "White Concrete", False),
    ("stone", "Stone", False),
    ("cobblestone", "Cobblestone", False),
    ("dirt", "Dirt", False),
    ("sand", "Sand", False),
    ("oak_planks", "Oak Planks", False),
    ("bricks", "Bricks", False),
    ("stone_bricks", "Stone Bricks", False),
    ("terracotta", "Terracotta", False),
    ("obsidian", "Obsidian", False),
    ("netherrack", "Netherrack", False),
    ("sponge", "Sponge", False),
    ("iron_block", "Block of Iron", False),
    ("gold_block", "Block of Gold", False),
    ("diamond_block", "Block of Diamond", False),
    ("emerald_block", "Block of Emerald", False),
    ("redstone_block", "Block of Redstone", False),
    ("coal_block", "Block of Coal", False),
    ("glowstone", "Glowstone (gives off light)", False),
    ("note_block", "Note Block", False),
    ("bookshelf", "Bookshelf", False),
    ("glass", "Glass (see-through)", True),
    ("white_stained_glass", "White Stained Glass (see-through)", True),
    ("ice", "Ice (see-through)", True),
)

TARGET_IDS = tuple(item[0] for item in TARGET_BLOCKS)


def target_is_see_through(block_id: str) -> bool:
    for ident, _label, see_through in TARGET_BLOCKS:
        if ident == block_id:
            return see_through
    return False


def default_resourcepacks_dir() -> str:
    return os.path.join(os.path.expanduser("~"), ".minecraft", "resourcepacks")


def _flattened(face: Face, fill_color) -> Face:
    """Replace see-through pixels with a solid colour."""
    if fill_color is None:
        return face
    out = face.copy()
    out.pixels = [fill_color if p is None else p for p in out.pixels]
    return out


def texture_name(block_name: str, face_key: str) -> str:
    return "jackcraft_%s_%s" % (safe_name(block_name), face_key)


def build_model_json(block_name: str, translucent: bool = False) -> dict:
    """A cube whose six sides each use their own texture.

    Minecraft normally ignores see-through pixels on a solid block. Asking for
    force_translucent (the same trick vanilla glass uses) makes them work on
    any block, so a painted block really can have holes in it.
    """
    def reference(key):
        path = "minecraft:block/%s" % texture_name(block_name, key)
        if translucent:
            return {"force_translucent": True, "sprite": path}
        return path

    textures = {key: reference(key) for key in FACES}
    # The particle texture is what you see when the block breaks.
    textures["particle"] = "minecraft:block/%s" % texture_name(block_name, "north")
    return {"parent": "minecraft:block/cube", "textures": textures}


def build_pack_mcmeta(description: str, exact=None, wide=True) -> dict:
    major, minor = exact or DEFAULT_FORMAT
    pack = {
        "description": description,
        "pack_format": major,
    }
    if wide:
        pack["min_format"] = list(WIDE_MIN)
        pack["max_format"] = list(WIDE_MAX)
    else:
        pack["min_format"] = [major, minor]
        pack["max_format"] = [major, minor]
    return {"pack": pack}


def export_face_pngs(block, folder: str):
    """Write the six textures as separate PNG files."""
    os.makedirs(folder, exist_ok=True)
    written = []
    for key in FACES:
        path = os.path.join(folder, "%s_%s.png" % (safe_name(block.name), key))
        pngio.write_face(path, block.face(key))
        written.append(path)
    return written


def build_resource_pack(
    block,
    out_path: str,
    target_block: str = "white_wool",
    pack_name=None,
    exact_format=None,
    wide_range: bool = True,
    fill_color="#ffffff",
):
    """Write a ready-to-use .zip resource pack.

    fill_color=None keeps see-through pixels; the model then asks Minecraft to
    treat the block as translucent so the holes really show.
    """
    name = safe_name(block.name)
    if target_block not in TARGET_IDS:
        raise ValueError("unknown target block: %s" % target_block)

    pretty = block.attributes.get("display_name") or block.name
    title = pack_name or ("JackCraft - %s" % pretty)
    stamp = datetime.date.today().isoformat()
    description = "%s\n§7made in Jack's Block Shop · %s" % (pretty, stamp)

    faces = {key: _flattened(block.face(key), fill_color) for key in FACES}

    folder = os.path.dirname(os.path.abspath(out_path))
    if folder and not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as pack:
        pack.writestr(
            "pack.mcmeta",
            json.dumps(
                build_pack_mcmeta(description, exact_format, wide_range), indent=2
            ),
        )
        # The picture shown next to the pack in the game's menu.
        pack.writestr("pack.png", pngio.encode_scaled_face(faces["north"], 8))
        for key in FACES:
            pack.writestr(
                "assets/minecraft/textures/block/%s.png" % texture_name(name, key),
                pngio.encode_face(faces[key]),
            )
        pack.writestr(
            "assets/minecraft/models/block/%s.json" % target_block,
            json.dumps(build_model_json(name, translucent=fill_color is None), indent=2),
        )
        pack.writestr(
            "jackcraft_block.json",
            json.dumps(block.to_dict(), indent=1),  # so the pack can be reopened
        )

    return {
        "path": out_path,
        "title": title,
        "target_block": target_block,
        "replaces": target_block,
        "see_through_kept": fill_color is None,
    }
