"""Export et import de fêtes entières, dans un fichier JSON. L'import ajoute toujours : il ne remplace ni n'efface rien."""

from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import time

from . import VERSION, checks, picture
from .sharing import WAYS
from .store import KINDS, SETTINGS, new_token

FORMAT, EDITION = "nidoparty", 1
MAX_SIZE = 40_000_000  # octets
MAX_ROWS = 20_000  # lignes par fête et par table
TOKEN = re.compile(r"[\w-]{20,60}", re.A)
HOUSES, POLLS, LINES, COSTS = (f"(SELECT id FROM {t} WHERE event_id=?)" for t in ("households", "polls", "lines", "expenses"))
# Dans l'ordre où les recréer : (table, lignes d'une fête, colonnes qui désignent une ligne d'une autre table).
TABLES = [
    ("households", "event_id=?", {}),
    ("aliases", f"household_id IN {HOUSES}", {"household_id": "households"}),
    ("mails", f"household_id IN {HOUSES} AND status IN ('envoye','erreur')", {"household_id": "households"}),  # ce qui attend de partir ne partirait pas deux fois
    ("lines", "event_id=?", {}),
    ("quotes", f"line_id IN {LINES}", {"line_id": "lines"}),
    ("polls", "event_id=?", {}),
    ("poll_options", f"poll_id IN {POLLS}", {"poll_id": "polls"}),
    ("ballots", f"poll_id IN {POLLS}", {"poll_id": "polls", "household_id": "households"}),
    ("votes", f"option_id IN (SELECT id FROM poll_options WHERE poll_id IN {POLLS})", {"option_id": "poll_options", "household_id": "households"}),
    ("sharers", "event_id=?", {"household_id": "households"}),
    ("expenses", "event_id=?", {"payer_id": "sharers", "line_id": "lines"}),
    ("expense_for", f"expense_id IN {COSTS}", {"expense_id": "expenses", "sharer_id": "sharers"}),
]
CHOICES = {("mails", "kind"): {"invitation", "rappel", "sondage", "inscription"}, ("mails", "status"): {"envoye", "erreur"},
           ("mails", "channel"): {"mail", "sms", "whatsapp", "telephone"}, ("households", "answered_by"): {"", "invite", "organisateur"}}


# Réglages de l'application repris par bloc. Jamais un mot de passe ni une clé, ni la liaison avec la passerelle SMS, qui ne vaut rien sans eux.
PARTS = {"address": ("public_url",), "mail": ("smtp_host", "smtp_port", "smtp_security", "smtp_user", "from_name", "from_email"),
         "sms": ("phone_prefix", "sms_hour", "sms_day", "sms_people", "sms_from", "sms_to"), "free": ("free_user",)}
RETYPE = {"mail": "smtp_password", "sms": "sms_mode", "free": "free_key"}  # à refaire à la main, si c'était rempli


class Refused(ValueError):
    pass


def dump(store, ids, settings=True):
    """Tout ce qui appartient à ces fêtes et, au choix, les réglages de l'application, sans mot de passe ni clé."""
    parties = []
    with store.lock:
        for event_id in ids:
            event = store.one("SELECT * FROM events WHERE id=?", event_id)
            if not event:
                continue
            image = store.one("SELECT data FROM pictures WHERE event_id=?", event_id)
            parties.append({"event": event, "picture": base64.b64encode(image["data"]).decode() if image else "",
                            **{t: store.rows(f"SELECT * FROM {t} WHERE {where}", event_id) for t, where, _ in TABLES}})
        now = store.settings()
    extra = {"settings": {k: now[k] for keys in PARTS.values() for k in keys}, "retype": [part for part, k in RETYPE.items() if now[k]]} if settings else {}
    return {"format": FORMAT, "edition": EDITION, "version": VERSION, "exported": time.strftime("%Y-%m-%d"), "parties": parties, **extra}


def read(raw):
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("parties"), list):
        raise Refused("Ce fichier n'est pas un export de NidoParty")
    if data.get("edition") != EDITION:
        raise Refused("Ce fichier vient d'une version plus récente : mettez NidoParty à jour")
    parties = data["parties"]
    if not parties or not all(isinstance(p, dict) and isinstance(p.get("event"), dict) and isinstance(p["event"].get("title"), str) for p in parties):
        raise Refused("Ce fichier n'est pas un export de NidoParty")
    return data


def _settings(data, model):
    given = data.get("settings")
    if not isinstance(given, dict):  # export de la 0.6.16 ou d'avant, ou fait sans les réglages
        return {}
    try:
        values = model(**{k: given[k] for keys in PARTS.values() for k in keys if k in given}).model_dump(exclude_unset=True)
        full = SETTINGS | values
        if full["sms_from"] >= full["sms_to"] or full["smtp_security"] == "none" and full["smtp_user"]:
            raise ValueError
    except ValueError as err:
        raise Refused("Réglages illisibles dans ce fichier, rien n'a été importé") from err
    return values | {"public_url": full["public_url"].rstrip("/")}


def offered(store, data, model):
    """Blocs de réglages du fichier qui changeraient quelque chose. empty : rien n'est encore réglé ici."""
    values, now, found = _settings(data, model), store.settings(), []
    says = {"address": lambda s: s["public_url"], "mail": lambda s: ", ".join(filter(None, (s["smtp_host"], s["from_email"]))), "sms": lambda s: "", "free": lambda s: s["free_user"]}
    for part, keys in PARTS.items():
        new = now | {k: values[k] for k in keys if k in values}
        if new != now and any(new[k] != SETTINGS[k] for k in keys):
            found.append({"part": part, "empty": all(now[k] == SETTINGS[k] for k in keys), "value": says[part](new), "now": says[part](now)})
    known = data.get("retype")
    return {"settings": found, "retype": [p for p in RETYPE if isinstance(known, list) and p in known]}


def merge(store, data, parts, model):
    """Réglages d'ici, avec les blocs choisis du fichier."""
    values, now = _settings(data, model), store.settings()
    new = now | {k: values[k] for part in parts for k in PARTS[part] if k in values}
    if (new["smtp_host"], new["smtp_user"]) != (now["smtp_host"], now["smtp_user"]):
        new["smtp_password"] = ""  # le mot de passe d'ici ne part jamais vers un autre serveur
    if new["free_user"] != now["free_user"]:
        new |= {"free_key": "", "free_alerts": False}
    return new


def apply(store, new):
    old = store.settings()
    store.set("settings", new)
    for channel in checks.WATCHED:
        if not checks.same(channel, old, new):
            checks.forget(store, channel)


def about(store, party):
    """Ce que le fichier contient, pour choisir. known : cette fête est déjà ici, l'importer en ferait une copie."""
    event, houses = party["event"], party.get("households")
    created = event.get("created")
    return {"title": event["title"][:120], "day": event["day"] if isinstance(event.get("day"), str) else "", "households": len(houses) if isinstance(houses, list) else 0,
            "known": isinstance(created, (int, float)) and bool(store.one("SELECT 1 FROM events WHERE created=?", created))}


def _row(store, table, row, model=None):
    """Garde les colonnes connues, contrôle leur type, puis applique les mêmes règles qu'une saisie."""
    if not isinstance(row, dict):
        raise ValueError
    kept = {}
    for column in store.rows(f"PRAGMA table_info({table})"):
        name, kind = column["name"], column["type"]
        if name not in row:
            continue
        value = row[name]
        good = (value is None and not column["notnull"] and name != "id"
                or kind == "TEXT" and isinstance(value, str) and len(value) <= 20_000 and "\x00" not in value
                or kind == "INTEGER" and type(value) is int and 0 <= value < 2**53
                or kind == "REAL" and type(value) in (int, float) and math.isfinite(value))
        if not good or value not in CHOICES.get((table, name), {value}):
            raise ValueError
        kept[name] = value
    if model:
        given = {k: v for k, v in kept.items() if k in model.model_fields and v is not None}
        kept |= {k: v for k, v in model(**given).model_dump().items() if k in given}
    return kept


def _add_party(store, party, models):
    event = _row(store, "events", party["event"], models["events"])
    if event.get("end_day") and not event.get("day", "") < event["end_day"]:
        raise ValueError
    frame = event.pop("frame", "")
    for name in ("id", "picture"):
        event.pop(name, None)
    event["created"] = event.get("created") or time.time()
    event.setdefault("sharing", int(bool(party.get("sharers"))))  # absent d'un export de la 0.6.7
    if "silent" not in event and party["event"].get("notify") == 0:  # export de la 0.6.8 : tout était coupé
        event["silent"] = " ".join(KINDS)
    ways = {k: event[k] for k in WAYS if k in event}
    payee = models["payee"](**ways)
    event |= {k: getattr(payee, k) for k in ways}
    token = event.pop("join_token", "")
    if token:  # le lien commun déjà partagé reste valable, sauf s'il sert déjà ici
        free = TOKEN.fullmatch(token) and not store.one("SELECT 1 FROM events WHERE join_token=?", token)
        event["join_token"] = token if free else new_token()
    event_id = store.insert("events", **event)
    if party.get("picture"):
        data = picture.clean(base64.b64decode(party["picture"], validate=True))
        if len(data) > picture.MAX_SIZE:
            raise ValueError
        if frame:
            models["frame"](**dict(zip("xywh", map(float, frame.split()), strict=True)))
        store.insert("pictures", event_id=event_id, data=data)
        store.update("events", event_id, picture=hashlib.sha256(data).hexdigest()[:12], frame=frame)
    ids = {}
    for table, _, links in TABLES:
        rows, ids[table] = party.get(table, []), {}
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise ValueError
        for row in rows:
            values = _row(store, table, row, models.get(table))
            old = values.pop("id", None)
            values |= {column: ids[to][values[column]] for column, to in links.items() if values.get(column) is not None}
            if "event_id" in values:
                values["event_id"] = event_id
            if table in ("households", "aliases"):
                taken = not TOKEN.fullmatch(values["token"]) or store.one("SELECT 1 FROM households WHERE token=? UNION SELECT 1 FROM aliases WHERE token=?", values["token"], values["token"])
                if taken and table == "aliases":
                    continue
                values["token"] = new_token() if taken else values["token"]
            if table == "polls":
                values["groups"] = _groups(values.get("groups", "[]"))
                values["winner"] = None
            ids[table][old] = store.insert(table, **values)
    if not ways:  # export de la 0.6.8 ou d'avant
        store.move_ways(event_id)
    for poll in party.get("polls", []):
        if poll.get("winner") is not None:
            store.update("polls", ids["polls"][poll["id"]], winner=ids["poll_options"][poll["winner"]])
    _check_polls(store, event_id, models["poll"])
    _check_expenses(store, event_id, models["expense"])
    return event_id


def _groups(raw):
    groups = json.loads(raw)
    if not isinstance(groups, list) or not all(isinstance(g, str) for g in groups):
        raise ValueError
    return json.dumps(groups, ensure_ascii=False)


def _check_polls(store, event_id, model):
    for p in store.rows("SELECT * FROM polls WHERE event_id=?", event_id):
        options = store.rows("SELECT label FROM poll_options WHERE poll_id=?", p["id"])
        model(question=p["question"], kind=p["kind"], multiple=p["multiple"], show_results=p["show_results"], groups=json.loads(p["groups"]), options=options)


def _check_expenses(store, event_id, model):
    for e in store.rows("SELECT * FROM expenses WHERE event_id=?", event_id):
        shared = [r["sharer_id"] for r in store.rows("SELECT sharer_id FROM expense_for WHERE expense_id=?", e["id"])]
        if e["kind"] == "remboursement":
            if e["payer_id"] is None or not shared:
                raise ValueError
            continue
        model(**{k: e[k] for k in model.model_fields if k in e} | {"amount": max(1, e["amount"]), "shared_by": shared})


def load(store, parties, models):
    """Ajoute ces fêtes, toutes ou aucune."""
    done = []
    with store.tx():
        for party in parties:
            try:
                done.append(_add_party(store, party, models))
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError, store.db.IntegrityError) as err:
                raise Refused(f"Fête illisible dans ce fichier, rien n'a été importé : {party['event']['title'][:120]}") from err
    return done
