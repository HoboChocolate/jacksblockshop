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


def merge_rects(face, step=1, cells=GRID):
    """Greedy rectangles of equal colour, so flat areas become one shape.

    A painted block is mostly large patches of one colour, and drawing each
    of the 256 pixels per face as its own little square is what used to make
    turning the block slow enough to need a coarse mode. Merging them first
    is exactly as accurate -- the squares have no outline, so a run of the
    same colour is indistinguishable from one big shape -- and a solid face
    collapses from 256 shapes to 1.

    Returns [(col, row, width, height, colour), ...] in grid units.
    """
    colours = [[face.get(c * step, r * step) for c in range(cells)]
               for r in range(cells)]
    used = [[False] * cells for _ in range(cells)]
    rects = []
    for row in range(cells):
        used_row = used[row]
        colour_row = colours[row]
        for col in range(cells):
            if used_row[col]:
                continue
            colour = colour_row[col]
            if colour is None:
                used_row[col] = True
                continue          # see-through pixel: draw nothing
            # Widen along this row while the colour holds.
            width = 1
            while (col + width < cells and not used_row[col + width]
                   and colour_row[col + width] == colour):
                width += 1
            # Then grow downwards, but only in whole rows of that width.
            height = 1
            while row + height < cells:
                below_used = used[row + height]
                below_colour = colours[row + height]
                if any(below_used[col + k] or below_colour[col + k] != colour
                       for k in range(width)):
                    break
                height += 1
            for r in range(row, row + height):
                mark = used[r]
                for c in range(col, col + width):
                    mark[c] = True
            rects.append((col, row, width, height, colour))
    return rects


def project_quads(block, yaw, pitch, scale, cx, cy, step=1, merge=True):
    """Build the shapes to draw, nearest face last.

    Every one of the 16x16 pixels is drawn at full resolution. Runs of the
    same colour are merged into single rectangles first (see merge_rects),
    which is what keeps a live drag smooth without dropping detail; pass
    merge=False for one shape per pixel.

    step is kept for callers that want a deliberately chunky preview; it
    samples every step-th pixel, so it is not pixel-honest and the app no
    longer uses it.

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

        # rotate() is a pure rotation, so it distributes over the sum
        # origin + u*uf + v*vf. Rotating the three basis vectors once each
        # therefore places every corner with two multiplies and two adds,
        # instead of a full rotation per corner.
        ro = rotate(origin, yaw_rad, pitch_rad)
        ru = rotate(u_vec, yaw_rad, pitch_rad)
        rv = rotate(v_vec, yaw_rad, pitch_rad)
        ox, oy = cx + ro[0] * scale, cy - ro[1] * scale
        ux, uy = ru[0] * scale, -ru[1] * scale
        vx, vy = rv[0] * scale, -rv[1] * scale

        shaded = {}

        def corner(col, row):
            u_frac = min(1.0, (col * step) / GRID)
            v_frac = min(1.0, (row * step) / GRID)
            return (ox + u_frac * ux + v_frac * vx,
                    oy + u_frac * uy + v_frac * vy)

        if merge:
            pieces = merge_rects(face, step, cells)
        else:
            pieces = [(c, r, 1, 1, face.get(c * step, r * step))
                      for r in range(cells) for c in range(cells)
                      if face.get(c * step, r * step) is not None]

        for col, row, width, height, colour in pieces:
            a = corner(col, row)
            b = corner(col + width, row)
            c2 = corner(col + width, row + height)
            d = corner(col, row + height)
            if factor < 1.0:
                fill = shaded.get(colour)
                if fill is None:
                    fill = shaded[colour] = shade(colour, factor)
            else:
                fill = colour
            quads.append(
                ((a[0], a[1], b[0], b[1], c2[0], c2[1], d[0], d[1]), fill)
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
