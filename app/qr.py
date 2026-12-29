"""QR code d'un lien, en image PNG, sans service extérieur."""

from __future__ import annotations

import struct
import zlib

import segno

SIDE = 12  # points par carré : net à l'impression
MARGIN = 4  # carrés blancs autour, demandés par la norme


def png(link):
    matrix = [bytes(row) for row in segno.make(link, error="m", micro=False).matrix]
    size = (len(matrix) + 2 * MARGIN) * SIDE
    blank, edge = b"\0" + b"\xff" * size, b"\xff" * (MARGIN * SIDE)
    lines = [blank] * (MARGIN * SIDE)
    for row in matrix:
        lines += [b"\0" + edge + b"".join((b"\0" if dark else b"\xff") * SIDE for dark in row) + edge] * SIDE
    raw = b"".join(lines + [blank] * (MARGIN * SIDE))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
