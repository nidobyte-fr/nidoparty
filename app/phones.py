"""Numéros de téléphone saisis librement, et longueur réelle d'un SMS."""

from __future__ import annotations

import re
import unicodedata

NUMBER = re.compile(r"(?:\+|\b00)?\(?\d(?:[ .\-()\u00a0\u202f]*\d){6,16}")
# Portables d'outre-mer composés en 0 : leur indicatif n'est pas le 33.
OVERSEAS = {"690": "590", "691": "590", "692": "262", "693": "262", "639": "262", "694": "594", "696": "596", "697": "596"}
GSM = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")
GSM_DOUBLE = set("^{}\\[~]|€")
PLAIN = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "«": '"', "»": '"', "\u2026": "...", "\u2013": "-", "\u2014": "-",
                       "\u00a0": " ", "\u202f": " ", "œ": "oe", "Œ": "OE"})


def normalize(text, prefix="33"):
    """Premier numéro de portable utilisable, en chiffres avec l'indicatif du pays, sans + ; vide si aucun ne convient."""
    for found in NUMBER.findall(text):
        raw = re.sub(r"\(0\)", "", found)
        digits = re.sub(r"\D", "", raw)
        if raw.startswith("+"):
            pass
        elif digits.startswith("00"):
            digits = digits[2:]
        elif digits.startswith("0"):
            digits = (OVERSEAS.get(digits[1:4], "33") if prefix == "33" else prefix) + digits[1:]
        elif not (digits.startswith(prefix) and len(digits) > 10):
            digits = prefix + digits  # un tableur a pu retirer le zéro du début
        if digits.startswith("33"):
            digits = "33" + digits[2:].lstrip("0")
            if not re.fullmatch(r"33[67]\d{8}", digits):
                continue  # numéro fixe ou incomplet
        if 8 <= len(digits) <= 15:
            return digits
    return ""


def simplify(text):
    """Un seul « ê » ou une apostrophe courbe fait passer le SMS de 160 à 70 caractères : ils sont remplacés si cela suffit."""
    out = ""
    for c in text.translate(PLAIN):
        if c not in GSM and c not in GSM_DOUBLE:
            c = unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode() or c
        out += c
    return out if set(out) <= GSM | GSM_DOUBLE else text


def parts(text):
    """Nombre de SMS réellement envoyés pour ce texte."""
    if set(text) <= GSM | GSM_DOUBLE:
        size, one, many = len(text) + sum(c in GSM_DOUBLE for c in text), 160, 153
    else:
        size, one, many = len(text.encode("utf-16-le")) // 2, 70, 67
    return 1 if size <= one else -(-size // many)
