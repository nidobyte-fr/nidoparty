"""SMS à l'organisateur à chaque réponse, par l'option « Notifications par SMS » de Free Mobile."""

from __future__ import annotations

import http.client
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import phones
from .worker import Worker

URL = os.environ.get("NIDOPARTY_FREE_URL", "https://smsapi.free-mobile.fr/sendmsg")
GROUP = float(os.environ.get("NIDOPARTY_ALERT_PAUSE", "60"))  # laisse à l'invité le temps de corriger, et regroupe les réponses proches
GAP = 300  # secondes au moins entre deux alertes
ERRORS = {400: "Identifiant ou clé manquant", 402: "Free limite les SMS envoyés en trop peu de temps",
          403: "Option non activée dans l'espace abonné Free Mobile, ou identifiant et clé incorrects"}


def ready(settings):
    return bool(settings["free_user"] and settings["free_key"])


def clean(key):
    """La clé seule, même collée avec des espaces, la suite de l'adresse d'exemple de Free ou l'adresse entière."""
    key = "".join(key.split())
    if found := re.search(r"(?:^|[?&])pass=([^&]*)", key):
        key = urllib.parse.unquote(found[1])
    return re.sub(r"&(?:msg|user)=.*", "", key)


def send(settings, text):
    """Code HTTP de Free, 0 si le service est injoignable. L'adresse contient la clé : elle ne va jamais dans le journal."""
    query = urllib.parse.urlencode({"user": settings["free_user"], "pass": clean(settings["free_key"]), "msg": text}, quote_via=urllib.parse.quote)
    try:
        with urllib.request.urlopen(f"{URL}?{query}", timeout=20) as answer:
            return answer.status
    except urllib.error.HTTPError as err:
        with err:
            return err.code
    except (OSError, http.client.HTTPException):
        return 0


def explain(code):
    return ERRORS.get(code, "Service SMS de Free injoignable pour le moment")


def _said(h):
    new = " (inscription à valider)" if h["pending"] else ""
    if h["answer"] == "non":
        return f"{h['name'][:40]} : non{new}"
    count = f"{h['r_adults']} ad." + (f" {h['r_children']} enf." if h["r_children"] else "")
    return f"{h['name'][:40]} : {'oui' if h['answer'] == 'oui' else 'peut-être'}, {count}{new}"


class Alerts(Worker):
    name = "alertes"

    def __init__(self, store):
        super().__init__(store)
        self.next_at = 0

    def add(self, house_id):
        if self.store.settings()["free_alerts"]:
            self.store.run("INSERT INTO alerts VALUES (?,?) ON CONFLICT(household_id) DO UPDATE SET at=excluded.at", house_id, time.time())

    def turn(self):
        settings, now = self.store.settings(), time.time()
        if not settings["free_alerts"] or not ready(settings):
            self.store.run("DELETE FROM alerts")
            return self.IDLE
        rows = self.store.rows("SELECT a.at, h.*, e.title FROM alerts a JOIN households h ON h.id=a.household_id JOIN events e ON e.id=h.event_id "
                               "WHERE a.at<=? AND h.answer!='' ORDER BY a.at", now - GROUP)
        if not rows or now < self.next_at:
            return min(self.IDLE, max(1, GROUP / 2))
        rows = [r for r in rows if r["event_id"] == rows[0]["event_id"]]
        more = f"\net {len(rows) - 3} autre{'s' if len(rows) > 4 else ''}" if len(rows) > 3 else ""
        code = send(settings, phones.simplify(f"{rows[0]['title'][:50]}\n" + "\n".join(map(_said, rows[:3])) + more))
        self.next_at = time.time() + GAP
        if code == 200 or code in (400, 403):  # un refus définitif ne sert à rien de le répéter
            for r in rows:
                self.store.run("DELETE FROM alerts WHERE household_id=? AND at=?", r["id"], r["at"])
        self.store.set("free_error", "" if code == 200 else explain(code))
        if code != 200:
            logging.warning("Alerte SMS Free : %s", explain(code))
        return self.IDLE
