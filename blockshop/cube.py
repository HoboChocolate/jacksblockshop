"""The maths for the spinning 3-D block preview.

No tkinter here either - this module just turns a block plus a camera angle
into a list of flat shapes with colours, which the canvas widget then draws.
"""

from __future__ import annotations

import math

from .model import FACES, GRID, shade

# Each face: where its texture's top-left corner sits in the cube, which way
# the texture's x and y axes point, and which way the face looks.
# The cube is 1 unit wide and centred on the origin.
# Axes: +x east, +y up, +z south.  (Minecraft's north is -z.)
FACE_GEOMETRY = {
    "up":    ((-0.5,  0.5, -0.5), ( 1, 0, 0), (0, 0,  1), (0,  1, 0)),
    "down":  ((-0.5, -0.5,  0.5), ( 1, 0, 0), (0, 0, -1), (0, -1, 0)),
    "north": (( 0.5,  0.5, -0.5), (-1, 0, 0), (0, -1, 0), (0, 0, -1)),
    "south": ((-0.5,  0.5,  0.5), ( 1, 0, 0), (0, -1, 0), (0, 0,  1)),
    "east":  (( 0.5,  0.5,  0.5), ( 0, 0,-1), (0, -1, 0), ( 1, 0, 0)),
    "west":  ((-0.5,  0.5, -0.5), ( 0, 0, 1), (0, -1, 0), (-1, 0, 0)),
}

# How much each side is darkened, copied from the way Minecraft lights blocks.
FACE_SHADE = {
    "up": 1.0,
    "down": 0.5,
    "north": 0.8,
    "south": 0.8,
    "east": 0.6,
    "west": 0.6,
}

# Looking at the Front, Right and Top - the same three-quarter view Minecraft
# uses for the block in your inventory.
DEFAULT_YAW = 215.0
DEFAULT_PITCH = 20.0


def rotate(point, yaw_rad: float, pitch_rad: float):
    """Spin a point around the block: yaw around the upright axis, then pitch."""
    x, y, z = point
    cos_y, sin_y = math.cos(yaw_rad), math.sin(yaw_rad)
    rx = x * cos_y + z * sin_y
    rz = -x * sin_y + z * cos_y
    cos_p, sin_p = math.cos(pitch_rad), math.sin(pitch_rad)
    ry = y * cos_p - rz * sin_p
    rz2 = y * sin_p + rz * cos_p
    return rx, ry, rz2


def visible_faces(yaw: float, pitch: float):
    """Which sides are turned towards us. A cube never shows more than three."""
    yaw_rad, pitch_rad = math.radians(yaw), math.radians(pitch)
    out = []
    for key in FACES:
        normal = FACE_GEOMETRY[key][3]
        if rotate(normal, yaw_rad, pitch_rad)[2] > 1e-6:
            out.append(key)
    return out


def project_quads(block, yaw, pitch, scale, cx, cy, step=1):
    """Build the little squares to draw, nearest face last.

    step=1 draws every one of the 16x16 pixels; a bigger step draws chunkier
    squares, which keeps things smooth while the block is being dragged.
    Returns a list of (coords, colour) where coords is 8 numbers: x1 y1 .. x4 y4.
    """
    yaw_rad, pitch_rad = math.radians(yaw), math.radians(pitch)
    step = max(1, min(GRID, int(step)))
    cells = (GRID + step - 1) // step

    quads = []
    for key in visible_faces(yaw, pitch):
        origin, u_vec, v_vec, _normal = FACE_GEOMETRY[key]
        face = block.face(key)
        factor = FACE_SHADE[key]

        # Project the corner grid once, then reuse the corners for each square.
        points = []
        for row in range(cells + 1):
            v_frac = min(1.0, (row * step) / GRID)
            for col in range(cells + 1):
                u_frac = min(1.0, (col * step) / GRID)
                px = origin[0] + u_vec[0] * u_frac + v_vec[0] * v_frac
                py = origin[1] + u_vec[1] * u_frac + v_vec[1] * v_frac
                pz = origin[2] + u_vec[2] * u_frac + v_vec[2] * v_frac
                rx, ry, _rz = rotate((px, py, pz), yaw_rad, pitch_rad)
                points.append((cx + rx * scale, cy - ry * scale))

        pitch_rows = cells + 1
        for row in range(cells):
            py0 = row * step
            for col in range(cells):
                color = face.get(col * step, py0)
                if color is None:
                    continue  # see-through pixel: draw nothing
                a = points[row * pitch_rows + col]
                b = points[row * pitch_rows + col + 1]
                c = points[(row + 1) * pitch_rows + col + 1]
                d = points[(row + 1) * pitch_rows + col]
                quads.append(
                    (
                        (a[0], a[1], b[0], b[1], c[0], c[1], d[0], d[1]),
                        shade(color, factor) if factor < 1.0 else color,
                    )
                )
    return quads


def outline(yaw, pitch, scale, cx, cy):
    """The silhouette of the cube, for a faint edge line behind the pixels."""
    yaw_rad, pitch_rad = math.radians(yaw), math.radians(pitch)
    corners = []
    for sx in (-0.5, 0.5):
        for sy in (-0.5, 0.5):
            for sz in (-0.5, 0.5):
                rx, ry, _rz = rotate((sx, sy, sz), yaw_rad, pitch_rad)
                corners.append((cx + rx * scale, cy - ry * scale))
    return corners
