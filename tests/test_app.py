import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest

from app import VERSION, ctx, main, public
from tests.conftest import MAIL

ROOT = Path(__file__).resolve().parent.parent
YES = {"answer": "oui", "adults": "2", "children": "3", "diet": "Sans gluten", "comment": "À bientôt"}


def test_versions_alignees():
    assert re.search(r"NIDOPARTY_VERSION:-(.+)}", (ROOT / "docker-compose.yml").read_text(encoding="utf-8"))[1] == VERSION
    assert re.search(r"^## (\S+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)[1] == VERSION


# --- Accès --------------------------------------------------------------------
def test_repere_de_la_branche_dev(host, monkeypatch):
    assert host.get("/api/state").json()["dev"] is False
    monkeypatch.setattr(main, "DEV", True)
    assert host.get("/api/state").json()["dev"] is True


def test_acces_organisateur(anonymous):
    assert anonymous.get("/api/state").status_code == 401
    assert anonymous.post("/api/login", json={"password": "non"}).status_code == 401
    anonymous.post("/api/login", json={"password": "motdepasse-test"})
    assert anonymous.get("/api/state").json()["direct"] is True
    assert anonymous.post("/api/events", json={"title": "x"}, headers={"x-nidoparty": "0"}).status_code == 403


def test_essais_de_mot_de_passe_limites(anonymous):
    codes = [anonymous.post("/api/login", json={"password": "non"}).status_code for _ in range(11)]
    assert codes[-1] == 429


def test_toutes_les_routes_sont_gardees(anonymous):
    open_paths = main.OPEN
    assert len(open_paths) == 11
    seen = 0
    for route in main.app.routes:
        for method in route.methods - {"HEAD"}:
            if route.path not in open_paths:
                seen += 1
                assert anonymous.request(method, re.sub(r"{\w+}", "1", route.path)).status_code == 401, route.path
    assert seen > 28


def test_ingress_seulement_dans_home_assistant(anonymous, monkeypatch):
    monkeypatch.setattr(main, "ADDON", True)
    assert anonymous.get("/api/state", headers={"x-forwarded-for": main.INGRESS_PEER}).status_code == 401
    monkeypatch.setattr(main, "INGRESS_PEER", "testclient")
    seen = anonymous.get("/api/state")
    assert seen.status_code == 200 and seen.json()["direct"] is False  # pas de proposition d'installer l'appli
    monkeypatch.setattr(main, "ADDON", False)  # en Docker, l'adresse d'Ingress ne prouve rien
    assert anonymous.get("/api/state").status_code == 401


def test_acces_direct_dans_home_assistant(anonymous, monkeypatch):
    monkeypatch.setattr(main, "ADDON", True)
    monkeypatch.setattr(main, "PASSWORD", "")
    assert anonymous.get("/").status_code == 200 and anonymous.get("/api/state").status_code == 401
    refused = anonymous.post("/api/login", json={"password": ""})
    assert refused.status_code == 403 and "admin_password" in refused.json()["detail"]
    monkeypatch.setattr(main, "PASSWORD", "choisi")
    assert anonymous.post("/api/login", json={"password": "faux"}).status_code == 401
    assert anonymous.post("/api/login", json={"password": "choisi"}).status_code == 200
    direct = anonymous.get("/api/state")
    assert direct.status_code == 200 and "choisi" not in direct.text and direct.headers["x-frame-options"] == "SAMEORIGIN"


def test_port_invites_ne_montre_rien_d_autre(guest, add, party):
    _, token = add()
    for path in ("/", "/api/state", f"/api/events/{party}", "/docs", "/openapi.json", "/i/", "/i/1", f"/i/{token[:-1]}", f"/i/{token}x", "/i/%25", "/../data/nidoparty.db"):
        r = guest.get(path)
        assert r.status_code == 404 and "Camille" not in r.text, path
    r = guest.get(f"/i/{token}")
    assert r.status_code == 200 and "script" not in r.headers["content-security-policy"] and r.headers["referrer-policy"] == "no-referrer"
    assert {r.path for r in public.app.routes} == {"/health", "/robots.txt", "/style.css", "/icon{rest}", "/i/{token}", "/i/{token}/fete.ics", "/i/{token}/qr.png", "/i/{token}/photo.jpg", "/e/{token}/photo.jpg", "/i/{token}/sondage/{poll}", "/i/{token}/paiement/{to}", "/i/{token}/remboursement", "/e/{token}"}


# --- Invités ------------------------------------------------------------------
def test_reponse_d_un_invite(host, guest, add, party):
    house, token = add(notes="note privée")
    page = guest.get(f"/i/{token}").text
    assert "&lt;Camille&gt;" in page and "<Camille>" not in page and "note privée" not in page
    assert "samedi" not in page and "vendredi 28 août 2099 de 18h30 à 2h" in page.lower()
    r = guest.post(f"/i/{token}", data=YES)
    assert r.status_code == 303 and r.headers["location"] == f"{token}?ok=1#reponse"
    assert "votre réponse est enregistrée" in guest.get(f"/i/{token}?ok=1").text
    seen = host.get(f"/api/events/{party}").json()
    h = seen["households"][0]
    assert (h["answer"], h["r_adults"], h["r_children"], h["diet"], h["answered_by"]) == ("oui", 2, 3, "Sans gluten", "invite")
    assert seen["people"]["expected"] == seen["people"]["yes"] == 5 and "token" not in h
    guest.post(f"/i/{token}", data={"answer": "non", "adults": "9"})
    assert host.get(f"/api/events/{party}").json()["people"]["expected"] == 0


@pytest.mark.parametrize("bad", [{}, {"answer": "x"}, YES | {"adults": "-1"}, YES | {"adults": "99"}, YES | {"adults": "²"}, YES | {"adults": "0", "children": "0"},
                                 YES | {"adults": '"><b>'}])
def test_reponses_refusees(guest, add, bad):
    house, token = add()
    r = guest.post(f"/i/{token}", data=bad)
    assert r.status_code == 400 and 'role="alert"' in r.text and "><b>" not in r.text
    assert ctx.store.one("SELECT answer FROM households WHERE id=?", house)["answer"] == ""


def test_texte_hostile_echappe(host, guest, add):
    _, token = add(name="<img src=x>")
    guest.post(f"/i/{token}", data=YES | {"comment": "</textarea><script>alert(1)</script>", "diet": "<b>"})
    page = guest.get(f"/i/{token}").text
    assert "<script" not in page and "<img" not in page and "<b>" not in page


def test_limites_d_envoi(guest, add):
    _, token = add()
    assert guest.post(f"/i/{token}", content=b"answer=oui&comment=" + b"a" * 40_000).status_code == 413
    assert guest.post(f"/i/{token}", content=b"answer=\xff").status_code == 400
    assert [guest.post(f"/i/{token}", data=YES).status_code for _ in range(21)][-1] == 429
    _, other = add(name="Autre")
    assert guest.post(f"/i/{other}", data=YES).status_code == 303


def test_lien_remplace(host, guest, add):
    house, token = add()
    host.post(f"/api/households/{house}/link")
    assert guest.get(f"/i/{token}").status_code == 404


def test_reponses_closes(host, guest, add, party):
    _, token = add()
    event = host.get(f"/api/events/{party}").json()["event"]
    past = (date.today() - timedelta(days=1)).isoformat()
    base = {k: event[k] for k in main.Event.model_fields}
    host.put(f"/api/events/{party}", json=base | {"deadline": past})
    assert guest.post(f"/i/{token}", data=YES).status_code == 303
    for change in ({"deadline": past, "close_after": True}, {"day": past}):
        assert host.put(f"/api/events/{party}", json=base | change).status_code == 200
        assert guest.post(f"/i/{token}", data=YES).status_code == 403 and "closes" in guest.get(f"/i/{token}").text


def test_modification_croisee(host, guest, add):
    house, token = add()
    guest.post(f"/i/{token}", data=YES)
    body = {"name": "Famille Test", "answered": 0}
    assert host.put(f"/api/households/{house}", json=body).status_code == 409  # n'écrase pas la réponse arrivée entre-temps


def test_agenda(guest, add):
    _, token = add()
    r = guest.get(f"/i/{token}/fete.ics")
    assert "DTSTART:20990828T163000Z\r\n" in r.text and "DTEND:20990829T000000Z\r\n" in r.text and "LOCATION:1 rue du Test\\nVille" in r.text


# --- Import et export -----------------------------------------------------------
def test_import_tableur(host, party):
    csv = ("Total estimé;3;;;;;;;\r\n;;;;;;;;\r\nPersonne ou foyer;Groupe;Adultes;Enfants;Invitation;Réponse;Contact;Régime, allergies;Notes\r\n"
           "Famille Été;Amis;2;1;Sûr;En attente;ete@exemple.fr, 06 00 00 00 00;Végétarien;\r\nLéo;;;;À voir;Peut-être;0600000001;;\r\n;;4;;;;;;\r\n"
           "Famille ete;;1;;;;;;\r\nTrop;;abc;;;;;;\r\n")
    url = f"/api/events/{party}/import"
    seen = host.post(url, content=csv.encode("cp1252")).json()
    assert [i["name"] for i in seen["items"]] == ["Famille Été", "Léo"] and len(seen["warnings"]) == 3 and seen["added"] == 0
    assert host.get(f"/api/events/{party}").json()["households"] == []
    assert host.post(url + "?dry=false", content=csv.encode()).json()["added"] == 2
    a, b = host.get(f"/api/events/{party}").json()["households"]
    assert (a["email"], a["phone"], a["adults"], a["children"]) == ("ete@exemple.fr", "06 00 00 00 00", 2, 1)
    assert (b["invite"], b["answer"], b["adults"], b["r_adults"], b["phone"]) == ("avoir", "peutetre", 1, 1, "0600000001")
    assert host.post(url + "?dry=false", content=csv.encode()).json()["added"] == 0
    assert host.post(url, content=b"a;b\r\n1;2").status_code == 400


def test_export_reimportable(host, guest, add, party):
    house, token = add(name="Zoé", phone="+33600000000", email="zoe@exemple.fr", notes="a;b")
    guest.post(f"/i/{token}", data=YES | {"comment": '=HYPERLINK("http://x")'})
    out = host.get(f"/api/events/{party}/export.csv").content
    text = out.decode("utf-8-sig")
    assert "'=HYPERLINK" in text and "'+336" in text
    other = host.post("/api/events", json={"title": "Autre"}).json()["id"]
    assert host.post(f"/api/events/{other}/import?dry=false", content=out).json()["added"] == 1
    h = host.get(f"/api/events/{other}").json()["households"][0]
    assert (h["phone"], h["email"], h["notes"], h["answer"]) == ("+33600000000", "zoe@exemple.fr", "a;b", "oui")


# --- Budget -------------------------------------------------------------------
def test_budget(host, guest, add, party):
    add()
    line = {"label": "Traiteur", "status": "reserve", "amount": 2550, "per_person": True}
    made = host.post(f"/api/events/{party}/lines", json=line).json()["id"]
    host.post(f"/api/events/{party}/lines", json={"label": "Sono", "status": "devis", "amount": 10000})
    host.post(f"/api/events/{party}/lines", json={"label": "Autre", "status": "annule", "amount": 99999})
    seen = lambda: host.get(f"/api/events/{party}").json()  # noqa: E731
    pay = lambda **e: host.post(f"/api/events/{party}/expenses", json={"line_id": made} | e)  # noqa: E731
    assert seen()["money"] == {"planned": 17650, "booked": 7650, "paid": 0}
    assert pay(label="Acompte", amount=3000, day="2099-01-01").status_code == 200
    rest = pay(label="Solde", amount=4650, due="2099-08-28", paid=False).json()["id"]
    assert seen()["money"] == {"planned": 17650, "booked": 7650, "paid": 3000} and seen()["lines"][0]["paid"] == 3000
    pay(label="Courses", amount=1000, line_id=None)  # sans prestation : s'ajoute au budget
    assert seen()["money"] == {"planned": 18650, "booked": 8650, "paid": 4000}
    host.put(f"/api/expenses/{rest}", json={"label": "Solde", "amount": 5650, "line_id": made})  # plus cher que prévu
    assert seen()["money"] == {"planned": 19650, "booked": 9650, "paid": 9650}
    assert host.put(f"/api/lines/{made}", json=line).status_code == 200 and seen()["money"]["paid"] == 9650
    host.put(f"/api/lines/{made}", json=line | {"status": "annule"})  # un acompte versé reste dépensé
    assert seen()["money"] == {"planned": 19650, "booked": 9650, "paid": 9650}
    assert pay(label="x", amount=1, due="2099-02-30").status_code == 422
    far = host.post("/api/events", json={"title": "Autre"}).json()["id"]
    assert host.post(f"/api/events/{far}/expenses", json={"label": "x", "amount": 1, "line_id": made}).status_code == 400


def test_prestation_supprimee(host, party):
    line = host.post(f"/api/events/{party}/lines", json={"label": "Sono", "amount": 500}).json()["id"]
    for paid in (True, False):
        host.post(f"/api/events/{party}/expenses", json={"label": "Acompte", "amount": 200, "line_id": line, "paid": paid})
    host.delete(f"/api/lines/{line}")
    seen = host.get(f"/api/events/{party}").json()
    assert [(e["label"], e["line_id"], e["paid"]) for e in seen["sharing"]["expenses"]] == [("Sono : Acompte", None, 1)] and seen["money"]["paid"] == 200


def test_suppression_efface_tout(host, add, party):
    add()
    host.post(f"/api/events/{party}/lines", json={"label": "Sono"})
    host.post(f"/api/events/{party}/expenses", json={"label": "x", "amount": 1, "line_id": 1})
    assert host.delete(f"/api/events/{party}").status_code == 200
    assert all(ctx.store.one(f"SELECT COUNT(*) n FROM {t}")["n"] == 0 for t in ("events", "households", "lines", "expenses", "quotes", "mails"))


# --- Réglages -----------------------------------------------------------------
def test_mot_de_passe_smtp_protege(host):
    assert host.put("/api/settings", json=MAIL).status_code == 200
    assert "secret-smtp" not in host.get("/api/state").text and host.get("/api/state").json()["settings"]["has_password"]
    keep = {k: v for k, v in MAIL.items() if k != "smtp_password"}
    assert host.put("/api/settings", json=keep | {"from_name": "Alex"}).status_code == 200
    assert ctx.store.settings()["smtp_password"] == "secret-smtp" and ctx.store.settings()["public_url"] == "https://fete.exemple.fr"
    assert host.put("/api/settings", json=keep | {"smtp_host": "autre.exemple"}).status_code == 400
    assert host.put("/api/settings", json=MAIL | {"smtp_security": "none"}).status_code == 400
    assert host.put("/api/settings", json=MAIL | {"public_url": "javascript:alert(1)"}).status_code == 422


# --- Mise à niveau ------------------------------------------------------------
def test_base_de_la_version_0_1_0(tmp_path):
    from app.store import Store
    path = str(tmp_path / "ancienne.db")
    old = sqlite3.connect(path)
    old.execute("""CREATE TABLE events (id INTEGER PRIMARY KEY, title TEXT NOT NULL, day TEXT NOT NULL DEFAULT '', start TEXT NOT NULL DEFAULT '',
      stop TEXT NOT NULL DEFAULT '', place TEXT NOT NULL DEFAULT '', host TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '', message TEXT NOT NULL DEFAULT '',
      deadline TEXT NOT NULL DEFAULT '', close_after INTEGER NOT NULL DEFAULT 0, theme TEXT NOT NULL DEFAULT 'nuit', budget INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL)""")
    old.execute("INSERT INTO events (title, created) VALUES ('Fête', 1)")
    old.commit()
    old.close()
    for _ in range(2):
        store = Store(path)
        event = store.one("SELECT * FROM events")
        store.close()
        assert event["title"] == "Fête" and event["show_shares"] == event["join_open"] == 0 and event["join_token"] == ""


# --- Prestations ----------------------------------------------------------------
def test_devis_retenu(host, party):
    a, b = {"provider": "Chez Alex", "amount": 90000}, {"provider": "Chez Sam", "contact": "06", "amount": 95000, "chosen": True}
    line = host.post(f"/api/events/{party}/lines", json={"label": "Traiteur", "status": "reserve", "quotes": [a, b]}).json()["id"]
    seen = host.get(f"/api/events/{party}").json()
    assert (seen["lines"][0]["provider"], seen["lines"][0]["contact"], seen["money"]["booked"]) == ("Chez Sam", "06", 95000)
    assert [q["chosen"] for q in seen["lines"][0]["quotes"]] == [0, 1]
    assert host.put(f"/api/lines/{line}", json={"label": "Traiteur", "quotes": [a | {"chosen": True}, b]}).status_code == 422
    host.put(f"/api/lines/{line}", json={"label": "Traiteur", "status": "devis", "quotes": [a]})
    assert host.get(f"/api/events/{party}").json()["money"] == {"planned": 0, "booked": 0, "paid": 0}


# --- Dates et envois ----------------------------------------------------------
@pytest.mark.parametrize("given, french, english, calendar", [
    ({"day": "2099-08-28"}, "Vendredi 28 août 2099", "Friday 28 August 2099", ("DTSTART;VALUE=DATE:20990828", "DTEND;VALUE=DATE:20990829")),
    ({"day": "2099-08-28", "start": "18:00"}, "Vendredi 28 août 2099 à partir de 18h", "Friday 28 August 2099 from 18:00", ("DTSTART:20990828T160000Z", "DTEND:20990828T200000Z")),
    ({"day": "2099-08-28", "stop": "23:30"}, "Vendredi 28 août 2099 jusqu&#x27;à 23h30", "Friday 28 August 2099 until 23:30", ("DTSTART;VALUE=DATE:20990828", "DTEND;VALUE=DATE:20990829")),
    ({"day": "2099-08-28", "end_day": "2099-08-30"}, "Du vendredi 28 août 2099 au dimanche 30 août 2099", "From Friday 28 August 2099 to Sunday 30 August 2099",
     ("DTSTART;VALUE=DATE:20990828", "DTEND;VALUE=DATE:20990831")),
    ({"day": "2099-08-28", "end_day": "2099-08-30", "start": "18:00"}, "Du vendredi 28 août 2099 à 18h au dimanche 30 août 2099", "From Friday 28 August 2099 at 18:00 to Sunday 30 August 2099",
     ("DTSTART:20990828T160000Z", "DTEND:20990830T220000Z")),
    ({"day": "2099-08-28", "end_day": "2099-08-30", "start": "18:00", "stop": "14:00"}, "Du vendredi 28 août 2099 à 18h au dimanche 30 août 2099 à 14h", "at 18:00 to Sunday 30 August 2099 at 14:00",
     ("DTSTART:20990828T160000Z", "DTEND:20990830T120000Z")),
    ({"day": "2099-08-28", "end_day": "2099-08-28", "start": "18:00", "stop": "02:00"}, "Vendredi 28 août 2099 de 18h à 2h", "from 18:00 to 02:00", ("DTSTART:20990828T160000Z", "DTEND:20990829T000000Z"))])
def test_dates_facultatives(host, guest, add, party, given, french, english, calendar):
    _, token = add()
    assert host.put(f"/api/events/{party}", json={"title": "Fête"} | given).status_code == 200
    assert f"<dd>{french}</dd>" in guest.get(f"/i/{token}").text
    assert english in guest.get(f"/i/{token}", headers={"accept-language": "en"}).text
    found = guest.get(f"/i/{token}/fete.ics").text
    assert all(line + "\r\n" in found for line in calendar), found


def test_dates_refusees_et_fin_de_fete(host, party):
    for bad in ({"end_day": "2099-08-28"}, {"day": "2099-08-28", "end_day": "2099-08-27"}):
        assert host.put(f"/api/events/{party}", json={"title": "Fête"} | bad).status_code == 400
        assert host.post("/api/events", json={"title": "Fête"} | bad).status_code == 400
    around = [(date.today() + timedelta(days=n)).isoformat() for n in (-1, 1)]
    host.put(f"/api/events/{party}", json={"title": "Fête", "day": around[0], "end_day": around[1]})
    assert not host.get(f"/api/events/{party}").json()["event"]["closed"]


@pytest.mark.parametrize("typed, kept", [("fete.exemple.fr", "https://fete.exemple.fr"), (" Fete.Exemple.fr/ ", "https://fete.exemple.fr"), ("HTTPS://fete.exemple.fr/a", "https://fete.exemple.fr/a"), ("http://fete.exemple.fr", "http://fete.exemple.fr"),
                                         ("192.168.1.20:8098", "http://192.168.1.20:8098"), ("fete.exemple.fr:8443", "https://fete.exemple.fr:8443"), ("", "")])
def test_adresse_completee(host, typed, kept):
    assert host.put("/api/settings", json={"public_url": typed}).status_code == 200 and ctx.store.settings()["public_url"] == kept


@pytest.mark.parametrize("typed", ["fete", "javascript:alert(1)", "javascript:x.fr", "ma_fete.exemple.fr", "ftp://exemple.fr", "a b.fr", "moi@exemple.fr"])
def test_adresse_refusee(host, typed):
    assert host.put("/api/settings", json={"public_url": typed}).status_code == 422
