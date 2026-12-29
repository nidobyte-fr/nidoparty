"""État des envois automatiques : un canal ne sert que si un essai a réussi avec ses réglages actuels."""

from __future__ import annotations

import time

WATCHED = {"mail": ("smtp_host", "smtp_port", "smtp_security", "smtp_user", "smtp_password", "from_email"),
           "sms": ("sms_mode", "sms_url", "sms_user", "sms_password", "sms_sim")}


def filled(settings, channel):
    """Champs remplis, sans rien dire de leur justesse."""
    if channel == "mail":
        return bool(settings["smtp_host"] and settings["from_email"])
    return bool(settings["sms_mode"] and settings["sms_user"] and settings["sms_password"] and (settings["sms_mode"] == "cloud" or settings["sms_url"]))


def same(channel, one, two):
    return all(one[k] == two[k] for k in WATCHED[channel])


def record(store, channel, settings, reason=""):
    """Note un envoi réussi, ou la panne du canal. Un résultat obtenu avec d'anciens réglages ne compte pas."""
    with store.lock:
        if same(channel, settings, store.settings()):
            store.set(f"check_{channel}", {"at": time.time(), "reason": reason})


def forget(store, channel):
    store.set(f"check_{channel}", None)


def state(store, channel):
    """state : '' (non réglé), essai (à faire), ok ou panne, avec la raison et la date."""
    check = store.get(f"check_{channel}") or {}
    if not filled(store.settings(), channel):
        return {"state": "", "reason": "", "at": 0}
    reason = (store.get("sms_paused", "") if channel == "sms" else "") or check.get("reason", "")
    return {"state": "panne" if reason else "ok" if check else "essai", "reason": reason, "at": check.get("at", 0)}


def passed(store, channel):
    """Dernier essai ou envoi réussi. Des SMS en pause peuvent encore être mis en attente."""
    check = store.get(f"check_{channel}")
    return filled(store.settings(), channel) and bool(check) and not check["reason"]


def working(store, channel):
    return state(store, channel)["state"] == "ok" and bool(store.settings()["public_url"])
