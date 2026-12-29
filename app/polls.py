"""Sondages : une voix par foyer, donnée depuis son lien personnel."""

from __future__ import annotations

import json
import time

from .guests import norm


def load(store, event_id, open_only=False, house_id=0):
    """Sondages d'une fête, avec leurs choix et les foyers qui ont voté. Une inscription à valider ne compte que pour elle-même (house_id)."""
    polls = store.rows("SELECT * FROM polls WHERE event_id=?" + (" AND closed=0" if open_only else "") + " ORDER BY closed, id", event_id)
    options = store.rows("SELECT o.* FROM poll_options o JOIN polls p ON p.id=o.poll_id WHERE p.event_id=? ORDER BY o.rank, o.id", event_id)
    votes = store.rows("SELECT v.option_id, v.household_id FROM votes v JOIN households h ON h.id=v.household_id WHERE h.event_id=? AND (h.pending=0 OR h.id=?)", event_id, house_id)
    ballots = store.rows("SELECT b.* FROM ballots b JOIN households h ON h.id=b.household_id WHERE h.event_id=? AND (h.pending=0 OR h.id=?)", event_id, house_id)
    houses = store.rows("SELECT id, grp FROM households WHERE event_id=? AND (pending=0 OR id=?)", event_id, house_id)
    for p in polls:
        p["groups"] = json.loads(p["groups"])
        p["for"] = [h["id"] for h in houses if concerns(p, h["grp"])]  # seuls ces foyers voient le sondage, et leurs voix comptent
        p["options"] = [{"id": o["id"], "label": o["label"], "voters": [v["household_id"] for v in votes if v["option_id"] == o["id"] and v["household_id"] in p["for"]]}
                        for o in options if o["poll_id"] == p["id"]]
        p["voted"] = [b["household_id"] for b in ballots if b["poll_id"] == p["id"] and b["household_id"] in p["for"]]
    return polls


def concerns(poll, group=""):
    """Vrai si le sondage s'adresse à ce groupe. Une personne qui s'inscrit n'en a pas encore."""
    return not poll["groups"] or norm(group) in map(norm, poll["groups"])


def save(store, event_id, data, poll_id=None):
    """Crée ou modifie un sondage. Un choix gardé garde ses voix, un choix retiré les perd."""
    options, fields = data.pop("options"), data | {"groups": json.dumps(data["groups"], ensure_ascii=False)}
    with store.tx():
        if poll_id:
            store.update("polls", poll_id, **fields)
        else:
            poll_id = store.insert("polls", event_id=event_id, created=time.time(), **fields)
        known = {o["id"] for o in store.rows("SELECT id FROM poll_options WHERE poll_id=?", poll_id)}
        kept = {o["id"] for o in options if o["id"] in known}
        for gone in known - kept:
            store.run("DELETE FROM poll_options WHERE id=?", gone)
        for rank, o in enumerate(options):
            if o["id"] in kept:
                store.update("poll_options", o["id"], label=o["label"], rank=rank)
            else:
                store.insert("poll_options", poll_id=poll_id, label=o["label"], rank=rank)
    return poll_id


def vote(store, poll_id, house_id, chosen):
    """Remplace le vote d'un foyer. Faux si le sondage est clos ou si un choix n'existe pas (plus)."""
    with store.tx():
        poll = store.one("SELECT * FROM polls WHERE id=? AND closed=0", poll_id)
        known = {o["id"] for o in store.rows("SELECT id FROM poll_options WHERE poll_id=?", poll_id)}
        if not poll or not set(chosen) <= known or (not poll["multiple"] and len(chosen) > 1):
            return False
        store.run("DELETE FROM votes WHERE household_id=? AND option_id IN (SELECT id FROM poll_options WHERE poll_id=?)", house_id, poll_id)
        store.run("INSERT OR REPLACE INTO ballots (poll_id, household_id, voted) VALUES (?,?,?)", poll_id, house_id, time.time())
        for option_id in chosen:
            store.insert("votes", option_id=option_id, household_id=house_id)
    return True


def move(store, source, target):
    """Donne les votes d'un foyer à un autre, sauf pour les sondages où cet autre a déjà voté."""
    for b in store.rows("SELECT poll_id FROM ballots WHERE household_id=? AND poll_id NOT IN (SELECT poll_id FROM ballots WHERE household_id=?)", source, target):
        store.run("UPDATE ballots SET household_id=? WHERE household_id=? AND poll_id=?", target, source, b["poll_id"])
        store.run("UPDATE votes SET household_id=? WHERE household_id=? AND option_id IN (SELECT id FROM poll_options WHERE poll_id=?)", target, source, b["poll_id"])


def waiting(polls, house_id):
    """Sondages ouverts auxquels ce foyer n'a pas répondu."""
    return [p for p in polls if not p["closed"] and house_id in p["for"] and house_id not in p["voted"]]
