"""État partagé par les deux serveurs web : base, envoi des mails, dossier de données."""

from __future__ import annotations

import os
import secrets
from datetime import date, datetime
from pathlib import Path

from .mailer import Mailer
from .store import Store

DATA = Path(os.environ.get("NIDOFETE_DATA", "/data"))

store: Store
mailer: Mailer


def open_all(data=None, worker=True):
    global store, mailer
    folder = Path(data or DATA)
    folder.mkdir(parents=True, exist_ok=True)
    store = Store(str(folder / "nidofete.db"))
    if not store.get("cookie_key"):
        store.set("cookie_key", secrets.token_hex(32))
    mailer = Mailer(store)
    if worker:
        mailer.start()


def close_all():
    mailer.stop()
    store.close()


def is_closed(event):
    """Les réponses ferment après la fête, ou après la date limite si l'organisateur l'a demandé."""
    today = date.today().isoformat()
    return bool((event["day"] and today > event["day"]) or (event["close_after"] and event["deadline"] and today > event["deadline"]))


def now():
    return datetime.now().astimezone()
