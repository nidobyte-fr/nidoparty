"""Envoi automatique de SMS par un téléphone Android équipé de SMS Gateway (sms-gate.app), avec des limites prudentes."""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import logging
import os
import random
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime

from . import NAME, checks, mailer, pages, phones
from .worker import Worker

PAUSE = float(os.environ.get("NIDOPARTY_SMS_PAUSE", "45"))  # secondes au moins entre deux SMS, plus un délai au hasard
CLOUD = "https://api.sms-gate.app/3rdparty/v1"
MONTH = 30 * 86400
GIVE_UP = 9000  # sans nouvelle du téléphone après ce délai, l'envoi est déclaré incertain
TEST_WAIT = 30  # secondes laissées au téléphone pour confirmer le SMS d'essai
MAX_TROUBLE = 3  # échecs de suite avant l'arrêt des envois


class Unreachable(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):  # le mot de passe ne suit pas une redirection
        return None


def ready(settings):
    return checks.filled(settings, "sms")


def call(settings, method, path, body=None):
    """Appelle la passerelle ; renvoie (code HTTP, contenu)."""
    base = CLOUD if settings["sms_mode"] == "cloud" else settings["sms_url"].rstrip("/")
    login = base64.b64encode(f"{settings['sms_user']}:{settings['sms_password']}".encode()).decode()
    request = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body else None,
                                     headers={"Authorization": f"Basic {login}", "Content-Type": "application/json", "User-Agent": "NidoParty"})
    direct = [urllib.request.ProxyHandler({})] if settings["sms_mode"] == "local" else []
    try:
        with urllib.request.build_opener(_NoRedirect, *direct).open(request, timeout=20) as answer:
            status, raw = answer.status, answer.read(200_000)
    except urllib.error.HTTPError as err:
        with err:
            return err.code, {}
    except (OSError, http.client.HTTPException) as err:
        raise Unreachable from err
    try:
        data = json.loads(raw)
    except ValueError:
        data = {}
    return status, data if isinstance(data, dict) else {}


def payload(settings, ref, number, text, ttl=3600):
    body = {"id": ref, "textMessage": {"text": text}, "phoneNumbers": ["+" + number], "ttl": int(ttl), "withDeliveryReport": False}
    return body | ({"simNumber": settings["sms_sim"]} if settings["sms_sim"] else {})


class Texter(Worker):
    name = "sms"

    def __init__(self, store, is_closed):
        super().__init__(store)
        self.is_closed, self.gap, self.note = is_closed, PAUSE, ""

    # --- Limites ---
    def _who(self, number):
        """Empreinte du numéro : compter les destinataires sans garder leur numéro."""
        return hmac.new(bytes.fromhex(self.store.get("cookie_key")), number.encode(), hashlib.sha256).hexdigest()

    def _used(self):
        now = time.time()
        total = lambda age: self.store.one("SELECT COALESCE(SUM(parts),0) n FROM sms_log WHERE at>?", now - age)["n"]  # noqa: E731
        return {"hour": total(3600), "day": total(86400), "people": self.store.one("SELECT COUNT(DISTINCT who) n FROM sms_log WHERE at>?", now - MONTH)["n"]}

    def limit(self, settings, number, parts):
        """Limite atteinte, en clair ; vide si le SMS peut partir."""
        used = self._used()
        if used["day"] and used["day"] + parts > settings["sms_day"]:
            return "Limite par jour atteinte, la suite partira plus tard"
        if used["hour"] and used["hour"] + parts > settings["sms_hour"]:
            return "Limite par heure atteinte, la suite partira plus tard"
        if used["people"] >= settings["sms_people"] and not self.store.one("SELECT 1 FROM sms_log WHERE who=? AND at>?", self._who(number), time.time() - MONTH):
            return "Limite de destinataires sur 30 jours atteinte"
        return ""

    def _log(self, ref, number, parts):
        self.store.run("DELETE FROM sms_log WHERE at<?", time.time() - MONTH)
        self.store.insert("sms_log", ref=ref, at=time.time(), parts=parts, who=self._who(number))

    def _unlog(self, ref):
        self.store.run("DELETE FROM sms_log WHERE ref=?", ref)

    # --- Arrêt en cas de problème ---
    def _trouble(self, reason, stop=False):
        count = self.store.get("sms_trouble", 0) + 1
        self.store.set("sms_trouble", count)
        if stop or count >= MAX_TROUBLE:
            self.store.set("sms_paused", reason)
            logging.warning("SMS arrêtés : %s", reason)

    def resume(self):
        self.store.set("sms_trouble", 0)
        self.store.set("sms_paused", "")
        self.wake.set()

    def status(self):
        settings = self.store.settings()
        return checks.state(self.store, "sms") | {"ready": checks.passed(self.store, "sms"), "paused": self.store.get("sms_paused", ""), "note": self.note, "used": self._used()}

    # --- Envoi ---
    def turn(self):
        with self.store.lock:
            settings = self.store.settings()
            flying = self.store.one("SELECT * FROM mails WHERE channel='sms' AND status='encours'")
        if flying:
            return self._follow(settings, flying)
        self.note = ""
        if not ready(settings) or not settings["public_url"] or self.store.get("sms_paused"):
            return self.IDLE
        with self.store.lock:
            row = self.store.one("SELECT * FROM mails WHERE channel='sms' AND status='attente' AND next_try<=? ORDER BY id LIMIT 1", time.time())
            if not row:
                return self.IDLE
            house, event, questions = mailer.context(self.store, row)
            number = phones.normalize(house["phone"], settings["phone_prefix"])
            error = mailer.outdated(row, house, event, questions) or ("Les réponses sont closes" if self.is_closed(event) else "")
            if not number.startswith(settings["phone_prefix"]):
                error = "Pas de numéro de portable utilisable"
            if error:
                mailer.finish(self.store, row, "erreur", error)
                return 0
            clock = datetime.now()
            if not settings["sms_from"] <= clock.hour < settings["sms_to"]:
                self.note = f"Les SMS partent entre {settings['sms_from']} h et {settings['sms_to']} h"
                return self.IDLE
            last = self.store.one("SELECT MAX(at) at FROM sms_log")["at"] or 0
            if (wait := last + self.gap - time.time()) > 0:
                return min(wait, self.gap)
            text = phones.simplify(pages.short(event, house, row["kind"], mailer.link(settings, house)))
            parts = phones.parts(text)
            if note := self.limit(settings, number, parts):
                self.note = note
                return self.IDLE
            ref = row["ref"] or secrets.token_hex(12)  # même identifiant à chaque essai : la passerelle refuse les doublons (code 409)
            self.store.update("mails", row["id"], status="encours", ref=ref, updated=time.time())
            self._log(ref, number, parts)
            self.gap = PAUSE * random.uniform(1, 1.7)
        # Passé l'heure de fin ou une heure d'attente, le téléphone n'envoie plus : pas de SMS en pleine nuit.
        left = (settings["sms_to"] - clock.hour) * 3600 - clock.minute * 60 - clock.second
        try:
            code, _ = call(settings, "POST", "/messages", payload(settings, ref, number, text, max(60, min(3600, left))))
        except Unreachable:
            code = 0
        if code in (200, 201, 202, 409) or code == 0 or code in (500, 502, 504):
            return 5  # accepté, ou doute : le suivi de cet identifiant tranche, sans jamais envoyer deux fois
        self._unlog(ref)
        if code in (401, 403):
            self.store.update("mails", row["id"], status="attente")
            self._trouble("Identifiant ou mot de passe refusé par la passerelle SMS", stop=True)
        elif code in (429, 503):
            self.store.update("mails", row["id"], status="attente", next_try=time.time() + 900)
            self._trouble("La passerelle SMS refuse de nouveaux messages pour le moment")
        else:
            mailer.finish(self.store, row, "erreur", f"SMS refusé par la passerelle (code {code})")
            self._trouble(f"Plusieurs SMS refusés par la passerelle (code {code})")
        return 5

    def _follow(self, settings, row):
        """Demande au téléphone ce qu'est devenu le SMS en cours. Le suivant attend."""
        try:
            code, data = call(settings, "GET", f"/messages/{row['ref']}") if ready(settings) else (0, {})
        except Unreachable:
            code, data = 0, {}
        state = str(data.get("state", ""))
        if code == 200 and state in ("Sent", "Delivered"):
            mailer.finish(self.store, row, "envoye")
            checks.record(self.store, "sms", settings)
            self.store.set("sms_trouble", 0)
            self.note = ""
            return 0
        if code == 200 and state in ("Failed", "Cancelled", "Cancelling"):
            people = data.get("recipients") or [{}]
            reason = str(people[0].get("error") or "") if isinstance(people, list) and isinstance(people[0], dict) else ""
            reason = "téléphone éteint, sans réseau ou limité" if "TTL" in reason else reason[:120]
            mailer.finish(self.store, row, "erreur", "SMS non parti" + (f" : {reason}" if reason else ""))
            self._trouble("Plusieurs SMS de suite ne sont pas partis" + (f" : {reason}" if reason else ""))
            return 0
        if code == 404:  # jamais accepté par la passerelle : il peut repartir
            self._unlog(row["ref"])
            self.store.update("mails", row["id"], status="attente", next_try=time.time() + 60, tries=row["tries"] + 1)
            self._trouble("La passerelle SMS n'accepte pas les messages : vérifiez son adresse et le téléphone")
            return 5
        if time.time() - row["updated"] > GIVE_UP:
            mailer.finish(self.store, row, "erreur", "Sans nouvelle du téléphone, SMS peut-être reçu")
            self._trouble("Téléphone injoignable", stop=True)
            return 0
        self.note = "Le téléphone prépare l'envoi" if code == 200 else "Téléphone ou passerelle SMS injoignable, nouvel essai régulier"
        return 5 if code == 200 and time.time() - row["updated"] < 60 else self.IDLE

    def test(self, settings, number):
        """SMS d'essai vers l'organisateur ; renvoie une erreur en clair, ou rien si le téléphone a confirmé l'envoi."""
        with self.store.lock:
            if note := self.limit(settings, number, 1):
                return note
        error = self._try(settings, number)
        checks.record(self.store, "sms", settings, error)
        if not error:
            self.resume()
        return error

    def _try(self, settings, number):
        text, ref = phones.simplify(f"Essai de {NAME} : l'envoi de SMS fonctionne."), secrets.token_hex(12)
        self._log(ref, number, 1)
        try:
            code, _ = call(settings, "POST", "/messages", payload(settings, ref, number, text, 60))
            if code not in (200, 201, 202):
                self._unlog(ref)
                return {401: "Identifiant ou mot de passe refusé par la passerelle SMS", 403: "Identifiant ou mot de passe refusé par la passerelle SMS",
                        404: "Adresse de la passerelle SMS incorrecte"}.get(code, f"La passerelle SMS a refusé le message (code {code})")
            end = time.time() + TEST_WAIT
            while True:
                state = str(call(settings, "GET", f"/messages/{ref}")[1].get("state", ""))
                if state in ("Sent", "Delivered"):
                    return ""
                if state in ("Failed", "Cancelled", "Cancelling"):
                    return "Le téléphone n'a pas pu envoyer le SMS : vérifiez sa carte SIM et son réseau"
                if time.time() > end:
                    return "Le téléphone n'a pas confirmé l'envoi : vérifiez que l'appli est démarrée et qu'il a du réseau"
                time.sleep(2)
        except Unreachable:
            return "Passerelle SMS injoignable : vérifiez son adresse et que l'appli est démarrée"
