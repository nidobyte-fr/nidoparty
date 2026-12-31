"""État partagé par les deux serveurs web : base, envois, dossier de données."""

from __future__ import annotations

import os
import secrets
from datetime import date, datetime
from pathlib import Path

from .alerts import Alerts
from .mailer import Mailer
from .store import Store
from .texter import Texter

DATA = Path(os.environ.get("NIDOPARTY_DATA") or Path(__file__).resolve().parent.parent / "data")  # run.sh indique /data dans l'image

store: Store
mailer: Mailer
texter: Texter
alerts: Alerts


def open_all(data=None, worker=True):
    global store, mailer, texter, alerts
    folder = Path(data or DATA)
    folder.mkdir(parents=True, exist_ok=True)
    old, base = folder / "nidofete.db", folder / "nidoparty.db"
    if old.exists() and not base.exists():  # nom de la base jusqu'à la 0.6.13, gardé par une installation Docker
        for end in ("-wal", "-shm", ""):  # la base en dernier : une interruption se reprend au démarrage suivant
            if (part := folder / f"nidofete.db{end}").exists():
                part.rename(folder / f"nidoparty.db{end}")
    store = Store(str(base))
    if not store.get("cookie_key"):
        store.set("cookie_key", secrets.token_hex(32))
    mailer, texter, alerts = Mailer(store), Texter(store, is_closed), Alerts(store)
    if worker:
        for w in (mailer, texter, alerts):
            w.start()


def close_all():
    for w in (mailer, texter, alerts):
        w.stop()
    store.close()


def is_closed(event):
    """Les réponses ferment après la fête, ou après la date limite si l'organisateur l'a demandé."""
    today = date.today().isoformat()
    return bool((event["day"] and today > (event["end_day"] or event["day"])) or (event["close_after"] and event["deadline"] and today > event["deadline"]))


def now():
    return datetime.now().astimezone()
