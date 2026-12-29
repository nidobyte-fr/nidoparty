"""Image d'une fête : un JPEG, gardé sans ses données cachées (lieu et date de la prise de vue, appareil, miniature)."""

from __future__ import annotations

MAX_SIZE = 2_000_000  # octets ; la page de l'organisateur envoie déjà une image réduite
MAX_SIDE = 4000  # pixels


class Refused(ValueError):
    pass


def clean(raw):
    """Ne recopie que ce qui sert à afficher l'image. Ce qui suit sa fin, comme la vidéo d'une photo animée, est laissé."""
    try:
        return _clean(raw)
    except IndexError:  # fichier coupé
        raise Refused("Image illisible : essayez une photo JPEG ou PNG") from None


def _clean(raw):
    bad = Refused("Image illisible : essayez une photo JPEG ou PNG")
    if raw[:2] != b"\xff\xd8":
        raise bad
    out, at, sized, drawn = bytearray(raw[:2]), 2, False, False
    while True:
        if raw[at] != 0xFF:
            raise bad
        kind = raw[at + 1]
        if kind == 0xFF:  # remplissage
            at += 1
            continue
        if kind == 0xD9:
            if not (sized and drawn):
                raise bad
            return bytes(out + b"\xff\xd9")
        size = raw[at + 2] << 8 | raw[at + 3]
        end = at + 2 + size
        if size < 2 or end > len(raw):
            raise bad
        if kind in (0xC0, 0xC1, 0xC2):
            height, width = raw[at + 5] << 8 | raw[at + 6], raw[at + 7] << 8 | raw[at + 8]
            if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE):
                raise Refused("Image trop grande : 4000 pixels de côté au plus")
            sized = True
        elif kind not in (0xC4, 0xDA, 0xDB, 0xDD, 0xEE) and not (0xE0 <= kind <= 0xEF or kind == 0xFE):
            raise bad
        if kind == 0xDA:  # les points de l'image, jusqu'au prochain repère
            drawn = True
            while True:
                end = raw.find(b"\xff", end)
                if end < 0:
                    raise bad
                if raw[end + 1] != 0 and not 0xD0 <= raw[end + 1] <= 0xD7:
                    break
                end += 2
        if kind == 0xEE or not (0xE0 <= kind <= 0xEF or kind == 0xFE):  # 0xEE : sens des couleurs
            out += raw[at:end]
        at = end
