"""Version en ligne : toute l'app tourne dans le navigateur du visiteur, avec Pyodide, sans serveur.

worker.js charge ce module, lui transmet les requêtes de la page et range la base dans le navigateur. Rien ne sort de l'appareil :
l'envoi de mails et de SMS est refusé. La base de départ contient une fête fictive, et le visiteur peut créer la sienne.
"""

from __future__ import annotations

import asyncio
import json
import tempfile
import time
from datetime import date, timedelta
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from app import ctx, guests, main, public

DAY = 86400
MUTE = {"fr": "La version en ligne n'envoie aucun message. Installez NidoParty chez vous pour en envoyer.",
        "en": "The online version sends no messages. Install NidoParty at home to send some."}

# Nom, groupe, adultes, enfants, réponse, régimes cochés, message. Numéros réservés à la fiction par l'Arcep, adresses en example.org.
HOUSES = [
    ("Camille et Alex", "Hôte", 2, 1, "oui", [], ""),
    ("Famille Moreau", "Famille", 2, 2, "oui", ["Sans gluten"], "On apporte le gâteau au chocolat !"),
    ("Jeanne et Paul", "Famille", 2, 0, "oui", ["Végétarien"], "Hâte d'y être."),
    ("Famille Garnier", "Famille", 2, 3, "peutetre", [], "On vous confirme dès que le planning est connu."),
    ("Mamie Lucette", "Famille", 1, 0, "oui", ["Sans lactose"], ""),
    ("Inès", "Amis", 1, 0, "oui", ["Végan"], "Je peux venir plus tôt pour aider."),
    ("Hugo et Sarah", "Amis", 2, 0, "oui", [], ""),
    ("Famille Lambert", "Amis", 2, 1, "non", [], "Nous serons en vacances, bonne fête !"),
    ("Nora et Karim", "Amis", 2, 2, "oui", ["Halal"], ""),
    ("Théo", "Amis", 1, 0, "", [], ""),
    ("Louise et Marc", "Voisins", 2, 0, "oui", [], "Nous prêtons la grande table."),
    ("Famille Petit", "Voisins", 2, 2, "", [], ""),
    ("Yann", "Collègues", 1, 0, "peutetre", ["Sans arachide"], ""),
    ("Élodie et Sam", "Collègues", 2, 0, "", [], ""),
]


def party_day(today):
    """Dernier samedi d'un mois de mai à septembre, dans un mois et demi au moins."""
    day = today + timedelta(days=45)
    while not (day.weekday() == 5 and 5 <= day.month <= 9 and (day + timedelta(days=7)).month != day.month):
        day += timedelta(days=1)
    return day


async def fill(store, today):
    """La fête fictive, créée par les mêmes appels que les deux pages."""
    async def send(app, method, path, data, kind):
        status, _, body = await request(app, method, path, {"content-type": kind, "x-nidoparty": "1"}, data)
        assert status in (200, 303), f"{method} {path} : {status} {body[:300]}"
        return body

    async def call(path, body, method="POST"):
        return json.loads(await send(main.app, method, f"/api/{path}", json.dumps(body).encode(), "application/json")).get("id")

    async def guest(path, **fields):
        await send(public.app, "POST", path, urlencode(fields, doseq=True).encode(), "application/x-www-form-urlencoded")

    day = party_day(today)
    before = lambda n: (day - timedelta(days=n)).isoformat()  # noqa: E731
    ago = lambda n: (today - timedelta(days=n)).isoformat()  # noqa: E731
    event = await call("events", {
        "title": "Les 30 ans de Camille", "day": day.isoformat(), "start": "18:00", "stop": "02:00", "place": "Le jardin des Tilleuls\nAnnecy",
        "host": "Camille et Alex", "contact": "06 39 98 00 01", "deadline": before(21), "theme": "jardin", "budget": 250000,
        "message": "Trente ans, ça se fête au jardin ! Buffet, musique et guirlandes jusque tard dans la nuit.\nPrenez une petite laine pour la soirée.",
        "ask": "Une chanson à ajouter à la playlist ?", "sharing": True, "show_shares": True, "lodging": True, "lodging_join": True, "lodging_town": "Annecy",
        "lodging_list": "Chez Louise et Marc : une chambre d'amis, à demander à Camille"})
    await send(main.app, "POST", f"/api/events/{event}/picture", (main.WEB / "guirlandes.jpg").read_bytes(), "image/jpeg")
    await call(f"events/{event}/join", {"open": True})
    join = store.one("SELECT join_token FROM events WHERE id=?", event)["join_token"]

    ids, tokens = {}, {}
    for n, (name, group, adults, children, *_) in enumerate(HOUSES, 1):
        mail = guests.norm(name).replace(" ", ".")
        ids[name] = await call(f"events/{event}/households", {"name": name, "grp": group, "adults": adults, "children": children,
                                                        "phone": f"06 39 98 00 {n:02}", "email": "" if name in ("Théo", "Mamie Lucette") else f"{mail}@example.org"})
        tokens[name] = store.one("SELECT token FROM households WHERE id=?", ids[name])["token"]
        if group != "Hôte":
            await call(f"households/{ids[name]}/sent", {"kind": "invitation", "channel": "whatsapp" if n % 3 else "telephone"})

    menu = await call(f"events/{event}/polls", {"question": "Plutôt quel repas ?", "multiple": True, "show_results": True,
                                          "options": [{"label": "Buffet froid"}, {"label": "Barbecue"}, {"label": "Food truck"}]})
    brunch = await call(f"events/{event}/polls", {"question": "Un brunch le lendemain ?", "multiple": False, "groups": ["Famille"],
                                            "options": [{"label": "Oui, à 11 h"}, {"label": "Oui, plutôt à midi"}]})
    choices = {p: [o["id"] for o in store.rows("SELECT id FROM poll_options WHERE poll_id=? ORDER BY rank", p)] for p in (menu, brunch)}
    for n, (name, group, adults, children, answer, diets, comment) in enumerate(HOUSES):
        if not answer:
            continue
        page = f"/i/{tokens[name]}"
        await guest(page, **{"answer": answer, "adults": str(adults), "children": str(children), "regime": diets, "comment": comment})
        if answer != "non" and name != "Yann":
            picked = [choices[menu][n % 3], choices[menu][1]] if n % 3 != 1 else [choices[menu][1]]
            await guest(f"{page}/sondage/{menu}", **{"choix": [str(c) for c in picked]})
            if group == "Famille" and name != "Famille Garnier":
                await guest(f"{page}/sondage/{brunch}", **{"choix": str(choices[brunch][n % 2])})
    for name, reach in (("Manon et Jules", "manon@example.org"), ("Oscar", "06 39 98 00 42")):
        await guest(f"/e/{join}", **{"name": name, "reach": reach, "answer": "oui", "adults": "2" if " et " in name else "1", "children": "0"})

    line = lambda **body: call(f"events/{event}/lines", body)  # noqa: E731
    food = await line(label="Traiteur", status="reserve", quotes=[
        {"provider": "Les Saveurs du Lac", "contact": "04 65 71 00 01", "amount": 2800, "per_person": True, "notes": "Buffet et service compris", "chosen": True},
        {"provider": "La Table Verte", "contact": "contact@example.org", "amount": 3400, "per_person": True, "notes": "Produits bio"}])
    tent = await line(label="Barnum ou tente", provider="Loc'Jardin", status="reserve", amount=32000, notes="6 x 12 m, livré la veille")
    await line(label="Sono", provider="Son et Lumière", status="devis", amount=15000)
    await line(label="Gâteau", status="idee", amount=9000)

    spend = lambda **body: call(f"events/{event}/expenses", body)  # noqa: E731
    who = lambda *names: [{"household_id": ids[n]} for n in names]  # noqa: E731
    await call(f"events/{event}/payee", {"household_id": ids["Camille et Alex"], "pay_to": "06 39 98 00 01"}, "PUT")
    await spend(label="Acompte", amount=30000, paid=True, day=ago(12), line_id=food)
    await spend(label="Solde", amount=40000, paid=False, due=before(7), line_id=food)
    await spend(label="Location", amount=32000, paid=True, day=ago(9), line_id=tent)
    await spend(label="Borne photo", amount=36000, paid=True, day=ago(5), payer=who("Jeanne et Paul")[0],
          shared=who("Jeanne et Paul", "Famille Moreau", "Mamie Lucette", "Hugo et Sarah", "Inès"))
    await spend(label="Boissons", amount=12000, paid=True, day=ago(3), payer=who("Famille Moreau")[0], shared=who("Camille et Alex", "Famille Moreau", "Louise et Marc"))

    # Les invitations et les réponses s'étalent sur deux semaines, au lieu de dater toutes du premier affichage.
    now = time.time()
    store.run("UPDATE households SET created=?, invited=CASE WHEN invited THEN ? ELSE 0 END, answered=CASE WHEN answered THEN ?-(id*5%12+1)*? ELSE 0 END", now - 15 * DAY, now - 14 * DAY, now, DAY)
    store.run("UPDATE mails SET created=?, updated=?", now - 14 * DAY, now - 14 * DAY)


async def request(app, method, url, headers, body=b""):
    """Une requête à l'une des deux applications, sans réseau : (statut, en-têtes, corps)."""
    parts, sent, done, out = urlsplit(url), False, asyncio.Event(), {"status": 500, "headers": [], "body": b""}

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await done.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.start":
            out.update(status=message["status"], headers=message["headers"])
        elif message["type"] == "http.response.body":
            out["body"] += message.get("body", b"")
            if not message.get("more_body"):
                done.set()

    await app({"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1", "method": method, "scheme": "https",
               "path": parts.path, "raw_path": parts.path.encode(), "query_string": parts.query.encode(), "root_path": "", "client": ("127.0.0.1", 1), "server": ("localhost", 443),
               "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()]}, receive, send)
    return out["status"], [(k.decode(), v.decode()) for k, v in out["headers"]], out["body"]


class Online:
    """La base du visiteur, et ses témoins de connexion, que le navigateur ne transmet pas à une page servie sans serveur."""

    def __init__(self):
        main._allowed = lambda request: True  # le visiteur est l'organisateur de ses propres fêtes
        self.folder, self.cookies, self.seen = None, {}, 0

    def _open(self, data=None):
        if self.folder:
            ctx.close_all()
            self.folder.cleanup()
        self.folder = tempfile.TemporaryDirectory()
        if data:
            (Path(self.folder.name) / "nidoparty.db").write_bytes(data)
        ctx.open_all(self.folder.name, worker=False)

    async def start(self, site, today=None):
        """Nouvelle base, avec la fête fictive."""
        self._open()
        self.cookies = {}
        ctx.store.set("settings", {"public_url": site})
        await fill(ctx.store, today or date.today())
        self.seen = -1  # à enregistrer

    def load(self, data, cookies, site):
        self._open(data)
        self.cookies = json.loads(cookies)
        if ctx.store.settings()["public_url"] != site:
            ctx.store.set("settings", ctx.store.settings() | {"public_url": site})
        self.seen = self._state()

    def _state(self):
        return ctx.store.db.total_changes, json.dumps(self.cookies, sort_keys=True)

    def changed(self):
        """Ce qu'il faut ranger après une requête : (base, témoins), ou rien."""
        if self._state() == self.seen:
            return None
        self.seen = self._state()
        return ctx.store.db.serialize(), json.dumps(self.cookies)

    async def handle(self, side, method, url, headers, body, lang="fr"):
        """side : « o » pour l'organisateur, « g » pour les invités."""
        path, headers = urlsplit(url).path, dict(headers)
        if side == "o" and method == "POST" and (path.startswith("/api/settings/test") or path.startswith("/api/households/") and path.endswith("/mail")):
            return 400, [("content-type", "application/json")], json.dumps({"detail": MUTE[lang]}).encode()
        if path == "/api/parties/export":  # l'adresse de la version en ligne n'a rien à faire dans une vraie installation
            url = url.replace("settings=true", "settings=false")
        if self.cookies:
            headers["cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        status, found, out = await request(main.app if side == "o" else public.app, method, url, headers, body)
        for key, value in found:
            if key.lower() == "set-cookie":
                self.cookies |= {k: m.value for k, m in SimpleCookie(value).items()}
        # L'app s'affiche ici dans un cadre : ces protections visent un vrai serveur, exposé à d'autres sites.
        drop = {"set-cookie", "content-security-policy", "x-frame-options", "content-length"}
        return status, [(k, v) for k, v in found if k.lower() not in drop], out

    def pages(self):
        """Pages qu'un invité verrait, pour le menu de la version en ligne."""
        return [{"id": e["id"], "title": e["title"], "join": e["join_token"] if e["join_open"] else "",
                 "guests": sorted(ctx.store.rows("SELECT name, token FROM households WHERE event_id=?", e["id"]), key=lambda h: guests.norm(h["name"]))}
                for e in ctx.store.rows("SELECT id, title, join_token, join_open FROM events ORDER BY id")]


def without_threads():
    """Le navigateur n'a pas de fils d'exécution : ce que l'app leur confie est fait tout de suite."""
    from anyio import to_thread

    async def run_sync(func, *args, **_):
        return func(*args)
    to_thread.run_sync = run_sync
