"""Reading and writing PNG files with nothing but the standard library.

Minecraft block textures are 16x16 PNGs with transparency, which is a small
enough corner of the PNG spec to handle directly - so the app needs no pip
installs at all.
"""

from __future__ import annotations

import struct
import zlib

from .model import GRID, NPIX, Face, hex_to_rgb, rgb_to_hex

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


# --------------------------------------------------------------------------
# writing
# --------------------------------------------------------------------------
def _chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def encode_rgba(width: int, height: int, rows) -> bytes:
    """rows: a sequence of bytes-like objects, each width * 4 long (RGBA)."""
    raw = bytearray()
    for row in rows:
        if len(row) != width * 4:
            raise ValueError("row is %d bytes, expected %d" % (len(row), width * 4))
        raw.append(0)  # filter type 0 (None) - plain bytes
        raw.extend(row)
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        PNG_MAGIC
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _chunk(b"IEND", b"")
    )


def face_to_rows(face: Face):
    """One 16x16 face as RGBA rows. Transparent pixels become 0,0,0,0."""
    rows = []
    for y in range(GRID):
        row = bytearray()
        for x in range(GRID):
            color = face.get(x, y)
            if color is None:
                row.extend((0, 0, 0, 0))
            else:
                r, g, b = hex_to_rgb(color)
                row.extend((r, g, b, 255))
        rows.append(bytes(row))
    return rows


def encode_face(face: Face) -> bytes:
    return encode_rgba(GRID, GRID, face_to_rows(face))


def write_face(path: str, face: Face):
    with open(path, "wb") as handle:
        handle.write(encode_face(face))


def encode_scaled_face(face: Face, scale: int) -> bytes:
    """Blow a face up with hard pixel edges - used for the pack icon."""
    size = GRID * scale
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            color = face.get(x // scale, y // scale)
            if color is None:
                row.extend((0, 0, 0, 0))
            else:
                r, g, b = hex_to_rgb(color)
                row.extend((r, g, b, 255))
        rows.append(bytes(row))
    return encode_rgba(size, size, rows)


# --------------------------------------------------------------------------
# reading
# --------------------------------------------------------------------------
class PngError(Exception):
    pass


def _unfilter(raw: bytes, width: int, height: int, bpp: int) -> bytearray:
    """Undo the per-scanline filters. bpp = bytes per pixel."""
    stride = width * bpp
    out = bytearray(stride * height)
    pos = 0
    for y in range(height):
        if pos >= len(raw):
            raise PngError("image data ended early")
        filter_type = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        if len(line) != stride:
            raise PngError("image data ended early")
        pos += stride
        prev = out[(y - 1) * stride:y * stride] if y else bytearray(stride)
        if filter_type == 0:
            pass
        elif filter_type == 1:  # Sub
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif filter_type == 2:  # Up
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif filter_type == 3:  # Average
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif filter_type == 4:  # Paeth
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                upleft = prev[i - bpp] if i >= bpp else 0
                up = prev[i]
                p = left + up - upleft
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - upleft)
                if pa <= pb and pa <= pc:
                    pred = left
                elif pb <= pc:
                    pred = up
                else:
                    pred = upleft
                line[i] = (line[i] + pred) & 0xFF
        else:
            raise PngError("unknown filter type %d" % filter_type)
        out[y * stride:(y + 1) * stride] = line
    return out


def read_rgba(path: str):
    """Return (width, height, [(r, g, b, a), ...]) for a non-interlaced PNG."""
    with open(path, "rb") as handle:
        data = handle.read()
    if not data.startswith(PNG_MAGIC):
        raise PngError("that file is not a PNG")

    pos = len(PNG_MAGIC)
    width = height = depth = color_type = interlace = None
    idat = bytearray()
    palette = None
    trns = None

    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            width, height, depth, color_type, _comp, _filt, interlace = struct.unpack(
                ">IIBBBBB", body
            )
        elif tag == b"PLTE":
            palette = [tuple(body[i:i + 3]) for i in range(0, len(body), 3)]
        elif tag == b"tRNS":
            trns = body
        elif tag == b"IDAT":
            idat.extend(body)
        elif tag == b"IEND":
            break

    if width is None:
        raise PngError("the PNG has no header")
    if interlace:
        raise PngError("interlaced PNGs are not supported - re-save it plainly")
    if depth not in (8, 16):
        if not (color_type in (0, 3) and depth in (1, 2, 4)):
            raise PngError("only 8-bit (and 16-bit) PNGs are supported")

    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    if channels is None:
        raise PngError("unsupported PNG colour type %d" % color_type)

    raw = zlib.decompress(bytes(idat))

    if color_type in (0, 3) and depth < 8:
        # Unpack samples that are packed several to a byte (1, 2 or 4 bits).
        per_byte = 8 // depth
        mask = (1 << depth) - 1
        stride_in = (width * depth + 7) // 8
        flat = _unfilter(raw, stride_in, height, 1)
        indices = []
        for y in range(height):
            row = flat[y * stride_in:(y + 1) * stride_in]
            values = []
            for byte in row:
                for slot in range(per_byte):
                    shift = 8 - depth * (slot + 1)
                    values.append((byte >> shift) & mask)
            indices.extend(values[:width])
        if color_type == 0:
            # Grey levels: stretch 0..mask up to 0..255.
            indices = [value * 255 // mask for value in indices]
        samples = indices
        step = 1
    else:
        bpp = channels * (depth // 8)
        flat = _unfilter(raw, width, height, bpp)
        if depth == 16:
            samples = [flat[i] for i in range(0, len(flat), 2)]  # keep high byte
            step = channels
        else:
            samples = flat
            step = channels

    pixels = []
    for index in range(width * height):
        base = index * step
        if color_type == 0:
            value = samples[base]
            pixels.append((value, value, value, 255))
        elif color_type == 4:
            value = samples[base]
            pixels.append((value, value, value, samples[base + 1]))
        elif color_type == 2:
            pixels.append((samples[base], samples[base + 1], samples[base + 2], 255))
        elif color_type == 6:
            pixels.append(
                (samples[base], samples[base + 1], samples[base + 2], samples[base + 3])
            )
        else:  # palette
            entry = samples[base]
            if palette is None or entry >= len(palette):
                raise PngError("the PNG palette is broken")
            r, g, b = palette[entry]
            alpha = trns[entry] if trns and entry < len(trns) else 255
            pixels.append((r, g, b, alpha))
    return width, height, pixels


def read_face(path: str, alpha_cutoff: int = 128) -> Face:
    """Load a PNG as a 16x16 face, sampling down if it is bigger.

    Minecraft stores animated blocks (fire, water, portals) as a tall strip of
    frames stacked up, so a non-square image is read as its first frame only.
    """
    width, height, pixels = read_rgba(path)
    if width < 1 or height < 1:
        raise PngError("that PNG is empty")
    side = min(width, height)  # top-left square = frame one
    face = Face()
    for y in range(GRID):
        for x in range(GRID):
            sx = min(width - 1, x * side // GRID)
            sy = min(height - 1, y * side // GRID)
            r, g, b, a = pixels[sy * width + sx]
            face.set(x, y, None if a < alpha_cutoff else rgb_to_hex(r, g, b))
    return face
