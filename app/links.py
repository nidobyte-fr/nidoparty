"""Adresses de sites, telles que les gens les tapent : « fete.exemple.fr » suffit."""

from __future__ import annotations

import re

SITE = re.compile(r"(?:(https?)://)?((?:[\w-]+\.)+[\w-]+|localhost)(:\d{1,5})?(?=[/?#]|$)", re.I)
LOCAL = re.compile(r"(\d{1,3}(\.\d{1,3}){3}|localhost|.*\.local)")


def complete(value):
    """Ajoute https://, ou http:// pour un appareil du réseau local, et met le nom du site en minuscules. Le reste est laissé tel quel, à refuser plus loin."""
    if not isinstance(value, str):
        return value
    value = value.strip()
    found = SITE.match(value)
    if not found:
        return value
    scheme, host, port = found.groups()
    host = host.lower()
    scheme = (scheme or ("http" if LOCAL.fullmatch(host) else "https")).lower()
    return f"{scheme}://{host}{port or ''}{value[found.end():]}"
