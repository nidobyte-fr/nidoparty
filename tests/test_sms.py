"""SMS, WhatsApp et alertes Free, avec de faux services locaux : aucun SMS ne part des tests."""

import json
import sqlite3
import threading
from base64 import b64encode
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from app import alerts, ctx, phones, texter
from app.store import SCHEMA, Store
from tests.conftest import MAIL, checked


class Phone(BaseHTTPRequestHandler):
    """Même comportement que le serveur local de SMS Gateway : 202, 409 pour un identifiant connu, 404 pour un inconnu."""

    def log_message(self, *_):
        pass

    def reply(self, code, data=None):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(data or {}).encode())

    def do_POST(self):
        box, body = self.server, json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.headers["Authorization"] != "Basic " + b64encode(b"sms:secret").decode():
            return self.reply(401)
        if box.code == "coupe":  # accepté, mais la réponse se perd
            box.sent[body["id"]] = body
            return self.close_connection
        if box.code != 202:
            return self.reply(box.code)
        if body["id"] in box.sent:
            return self.reply(409)
        box.sent[body["id"]] = body
        self.reply(202, {"id": body["id"], "state": "Pending"})

    def do_GET(self):
        if self.path.startswith("/free"):
            self.server.free.append({k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()})
            return self.reply(self.server.code)
        ref = self.path.rsplit("/", 1)[1]
        if ref not in self.server.sent:
            return self.reply(404)
        self.reply(200, {"id": ref, "state": self.server.state, "recipients": [{"phoneNumber": "x", "state": self.server.state, "error": self.server.error}]})


@pytest.fixture
def phone():
    with ThreadingHTTPServer(("127.0.0.1", 0), Phone) as server:
        server.sent, server.free, server.code, server.state, server.error = {}, [], 202, "Sent", None
        server.url = f"http://127.0.0.1:{server.server_address[1]}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server
        server.shutdown()


@pytest.fixture
def ready(host, phone, monkeypatch):
    monkeypatch.setattr(texter, "PAUSE", 0)
    ctx.texter.gap = 0
    ctx.store.set("settings", {"public_url": "https://fete.exemple.fr", "sms_mode": "local", "sms_url": phone.url, "sms_user": "sms", "sms_password": "secret",
                               "sms_from": 0, "sms_to": 24})
    checked("sms")


def tune(**more):
    ctx.store.set("settings", ctx.store.settings() | more)


def send(host, party, *ids, kind="invitation"):
    return host.post(f"/api/events/{party}/mails", json={"kind": kind, "channel": "sms", "ids": ids})


def last(house):
    return ctx.store.one("SELECT * FROM mails WHERE household_id=? ORDER BY id DESC", house)


@pytest.mark.parametrize("text, prefix, number", [
    ("06 12 34 56 78", "33", "33612345678"), ("+33 (0)6.12.34.56.78", "33", "33612345678"), ("0033612345678", "33", "33612345678"),
    ("612345678", "33", "33612345678"), ("33612345678", "33", "33612345678"), ("Paul : 06-12-34-56-78", "33", "33612345678"),
    ("01 23 45 67 89 / 07 12 34 56 78", "33", "33712345678"), ("01 23 45 67 89", "33", ""), ("0692 12 34 56", "33", "262692123456"),
    ("+32 470 12 34 56", "33", "32470123456"), ("0470 12 34 56", "32", "32470123456"), ("", "33", ""), ("06 12", "33", ""), ("à demander", "33", "")])
def test_numeros(text, prefix, number):
    assert phones.normalize(text, prefix) == number


def test_longueur_reelle():
    assert phones.simplify("La fête de Zoé : ça commence à 18h\u00a0!") == "La fete de Zoé : ca commence à 18h !"
    assert phones.simplify("Fête 🎉") == "Fête 🎉"  # rien ne se gagne à retirer l'accent
    assert [phones.parts(t) for t in ("a" * 160, "a" * 161, "ê" * 70, "ê" * 71, "€" * 81)] == [1, 2, 1, 2, 2]


def test_boutons_et_envoi_note(host, party, add):
    house, token = add(phone="06 12 34 56 78", name="Zoé & Cie")
    seen = host.get(f"/api/events/{party}").json()["households"][0]
    assert seen["number"] == "33612345678" and seen["auto"] and seen["texts"] == {}  # pas encore d'adresse publique
    tune(public_url="https://fete.exemple.fr")
    seen = host.get(f"/api/events/{party}").json()["households"][0]
    assert f"https://fete.exemple.fr/i/{token}" in seen["texts"]["invitation"]["text"] and "Zoé & Cie" in seen["texts"]["rappel"]["text"]
    assert host.post(f"/api/households/{house}/sent", json={"kind": "invitation", "channel": "whatsapp"}).status_code == 200
    assert host.post(f"/api/households/{house}/sent", json={"kind": "rappel", "channel": "sms"}).status_code == 422
    seen = host.get(f"/api/events/{party}").json()["households"][0]
    assert seen["invited"] > 0 and seen["mail"]["channel"] == "whatsapp" and not ctx.mailer.step()


def test_texte_personnalise(host, party, add):
    add()
    tune(public_url="https://fete.exemple.fr")
    event = {"title": "Fête", "day": "2099-08-28"}
    assert host.put(f"/api/events/{party}", json=event | {"sms_text": "Salut {nom}"}).status_code == 422
    assert host.put(f"/api/events/{party}", json=event | {"sms_text": "Salut {nom} ! {fete} {autre} {date} {lien}"}).status_code == 200
    text = host.get(f"/api/events/{party}").json()["households"][0]["texts"]["invitation"]["text"]
    assert text.startswith("Salut Famille Test ! Fête {autre} vendredi 28 août 2099 https://fete.exemple.fr/i/")


def test_envoi_automatique(host, party, add, phone, ready):
    a, token = add(phone="0612345678")
    b, _ = add(phone="0712345678", name="B")
    fixe, _ = add(phone="0123456789", name="Fixe")
    belge, _ = add(phone="+32470123456", name="Belge")
    assert send(host, party, a, b, fixe, belge).json() == {"added": 2, "skipped": 2}
    ctx.texter.turn()
    body = next(iter(phone.sent.values()))
    assert body["phoneNumbers"] == ["+33612345678"] and token in body["textMessage"]["text"] and 60 <= body["ttl"] <= 3600
    assert last(a)["status"] == "encours" and last(b)["status"] == "attente" and not ctx.mailer.step()
    phone.state = "Pending"
    ctx.texter.turn()
    assert len(phone.sent) == 1  # le suivant attend que le premier soit parti
    phone.state = "Sent"
    ctx.texter.turn()
    assert last(a)["status"] == "envoye"
    ctx.texter.turn(), ctx.texter.turn()
    assert last(b)["status"] == "envoye" and len(phone.sent) == 2
    assert send(host, party, a).json()["added"] == 0  # déjà invité il y a moins de trois jours
    log = ctx.store.rows("SELECT * FROM sms_log")
    assert len(log) == 2 and "612345678" not in str(log)


def test_reponse_perdue_sans_doublon(host, party, add, phone, ready):
    house, _ = add(phone="0612345678")
    send(host, party, house)
    phone.code = "coupe"
    ctx.texter.turn()
    assert last(house)["status"] == "encours"
    ctx.texter.turn()
    assert last(house)["status"] == "envoye" and len(phone.sent) == 1


def test_plafonds(host, party, add, phone, ready):
    ids = [add(phone=f"06123456{n:02}", name=f"F{n}")[0] for n in range(4)]
    send(host, party, *ids)
    size = host.get(f"/api/events/{party}").json()["households"][0]["texts"]["invitation"]["parts"]
    tune(sms_hour=size * 2)
    for _ in range(10):
        ctx.texter.turn()
    assert len(phone.sent) == 2 and "heure" in ctx.texter.note
    tune(sms_hour=60, sms_day=size * 3)
    for _ in range(10):
        ctx.texter.turn()
    assert len(phone.sent) == 3 and "jour" in ctx.texter.note
    tune(sms_day=200, sms_people=3)
    ctx.texter.turn()
    assert len(phone.sent) == 3 and "destinataires" in ctx.texter.note
    host.delete(f"/api/events/{party}")  # effacer la fête ne remet pas les compteurs à zéro
    assert ctx.texter.status()["used"]["day"] == size * 3
    assert host.put("/api/settings", json=MAIL | {"sms_hour": 61}).status_code == 422


def test_heures_et_pause(host, party, add, phone, ready, monkeypatch):
    a, b = add(phone="0612345678")[0], add(phone="0712345678", name="B")[0]
    send(host, party, a, b)
    hour = datetime.now().hour
    tune(sms_from=(hour + 1) % 24, sms_to=(hour + 1) % 24 + 1)
    ctx.texter.turn()
    assert not phone.sent and "partent entre" in ctx.texter.note
    tune(sms_from=0, sms_to=24)
    monkeypatch.setattr(texter, "PAUSE", 45)
    ctx.texter.turn(), ctx.texter.turn()
    assert ctx.texter.turn() > 30 and len(phone.sent) == 1


def test_arret_apres_trois_echecs(host, party, add, phone, ready):
    ids = [add(phone=f"06123456{n:02}", name=f"F{n}")[0] for n in range(5)]
    send(host, party, *ids)
    phone.state, phone.error = "Failed", "TTL expired"
    for _ in range(12):
        ctx.texter.turn()
    state = host.get("/api/state").json()["sms"]
    assert len(phone.sent) == 3 and "téléphone éteint" in state["paused"] and last(ids[3])["status"] == "attente"
    phone.state = "Sent"
    host.post("/api/sms/resume")
    ctx.texter.turn(), ctx.texter.turn()
    assert last(ids[3])["status"] == "envoye"


def test_mot_de_passe_refuse_garde_la_file(host, party, add, phone, ready):
    house, _ = add(phone="0612345678")
    tune(sms_password="faux")
    send(host, party, house)
    ctx.texter.turn(), ctx.texter.turn()
    assert last(house)["status"] == "attente" and "mot de passe" in ctx.texter.status()["paused"] and ctx.texter.status()["used"]["day"] == 0


def test_passerelle_injoignable_puis_revenue(host, party, add, phone, ready):
    house, _ = add(phone="0612345678")
    tune(sms_url="http://127.0.0.1:9")
    send(host, party, house)
    ctx.texter.turn(), ctx.texter.turn()
    assert last(house)["status"] == "encours" and "injoignable" in ctx.texter.note
    ref = last(house)["ref"]
    tune(sms_url=phone.url)
    ctx.texter.turn()  # inconnu de la passerelle : il repartira avec le même identifiant
    assert last(house)["status"] == "attente"
    ctx.store.run("UPDATE mails SET next_try=0")
    ctx.texter.turn(), ctx.texter.turn()
    assert last(house)["status"] == "envoye" and list(phone.sent) == [ref]


def test_reponse_entre_temps(host, guest, party, add, phone, ready):
    house, token = add(phone="0612345678")
    send(host, party, house, kind="rappel")
    guest.post(f"/i/{token}", data={"answer": "non"})
    ctx.texter.turn()
    assert last(house)["status"] == "erreur" and not phone.sent


def test_reglages_et_secrets(host, phone):
    body = MAIL | {"sms_mode": "local", "sms_url": phone.url + "/", "sms_user": "sms", "sms_password": "secret", "free_user": "12345678", "free_key": "cle-free", "free_alerts": True}
    assert host.put("/api/settings", json=body).status_code == 200
    text = host.get("/api/state").text
    assert "secret" not in text and "cle-free" not in text and '"has_free_key":true' in text.replace(" ", "")
    kept = body | {"sms_password": None, "free_key": None, "smtp_password": None}
    assert host.put("/api/settings", json=kept).status_code == 200 and ctx.store.settings()["sms_password"] == "secret" and ctx.store.settings()["free_key"] == "cle-free"
    assert host.put("/api/settings", json=kept | {"sms_url": "http://192.168.1.9:8080"}).status_code == 400  # le mot de passe ne part pas ailleurs
    assert host.put("/api/settings", json=body | {"sms_mode": "private", "sms_url": "http://sms.exemple.fr"}).status_code == 400
    assert host.put("/api/settings", json=body | {"sms_from": 20, "sms_to": 9}).status_code == 400
    assert host.post("/api/settings/test-sms", json={"to": "0612345678"}).status_code == 200 and len(phone.sent) == 1
    assert host.post("/api/settings/test-sms", json={"to": "0123456789"}).status_code == 400
    assert host.put("/api/settings", json=kept | {"sms_mode": ""}).status_code == 200 and ctx.store.settings()["sms_password"] == ""


def test_alerte_free(host, guest, party, add, phone, monkeypatch):
    monkeypatch.setattr(alerts, "URL", phone.url + "/free")
    monkeypatch.setattr(alerts, "GROUP", 0)
    links = [add(name=f"Foyer {n}")[1] for n in range(5)]
    yes = {"answer": "oui", "adults": "2", "children": "1"}
    guest.post(f"/i/{links[0]}", data=yes)
    assert not ctx.store.rows("SELECT * FROM alerts")  # option coupée par défaut
    tune(free_alerts=True, free_user="123", free_key=" cle&é\n")  # espaces d'un copier-coller
    phone.code = 200
    for token in links:
        guest.post(f"/i/{token}", data=yes)
    ctx.alerts.turn()
    assert len(phone.free) == 1 and phone.free[0]["user"] == "123" and phone.free[0]["pass"] == "cle&é"
    assert phone.free[0]["msg"] == "Les 40 ans de <Camille>\nFoyer 0 : oui, 2 ad. 1 enf.\nFoyer 1 : oui, 2 ad. 1 enf.\nFoyer 2 : oui, 2 ad. 1 enf.\net 2 autres"
    guest.post(f"/i/{links[0]}", data={"answer": "non"})
    ctx.alerts.turn()
    assert len(phone.free) == 1  # cinq minutes au moins entre deux alertes
    ctx.alerts.next_at, phone.code = 0, 402
    ctx.alerts.turn()
    assert len(ctx.store.rows("SELECT * FROM alerts")) == 1 and "trop peu de temps" in host.get("/api/state").json()["free_error"]
    ctx.alerts.next_at, phone.code = 0, 403
    ctx.alerts.turn()
    assert not ctx.store.rows("SELECT * FROM alerts") and "non activée" in host.get("/api/state").json()["free_error"]
    phone.code = 200
    assert host.post("/api/settings/test-free").status_code == 200 and host.get("/api/state").json()["free_error"] == ""


@pytest.mark.parametrize("pasted", ["AbC123", " AbC123\n", "AbC123&msg=%40%40TEXT%40%40", "pass=AbC123&msg=x", "https://smsapi.free-mobile.fr/sendmsg?user=1&pass=AbC123&msg=x"])
def test_cle_free_collee_avec_autre_chose(pasted):
    assert alerts.clean(pasted) == "AbC123"


def test_base_plus_ancienne(tmp_path):
    """Une base 0.2.1, sans canal ni identifiant de SMS, est complétée à l'ouverture."""
    db = sqlite3.connect(tmp_path / "vieux.db")
    db.executescript(SCHEMA)
    db.execute("INSERT INTO events (title, created) VALUES ('F', 1)")
    db.execute("INSERT INTO households (event_id, token, name, created) VALUES (1, 'x', 'A', 1)")
    db.execute("INSERT INTO mails (household_id, kind, status, created, updated) VALUES (1, 'invitation', 'encours', 1, 1)")
    db.commit()
    db.close()
    store = Store(str(tmp_path / "vieux.db"))
    mail = store.one("SELECT * FROM mails")
    store.close()
    assert mail["channel"] == "mail" and mail["status"] == "erreur"
