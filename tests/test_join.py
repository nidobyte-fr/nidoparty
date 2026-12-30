"""Lien commun : inscription par l'invité, validation par l'organisateur."""

import re

import pytest

from app import ctx, mailer, public, texter
from tests.conftest import MAIL, checked

ME = {"name": "Alex  Martin", "reach": "alex@exemple.fr", "answer": "oui", "adults": "2", "children": "1", "diet": "Végétarien", "comment": "Chouette"}


@pytest.fixture
def shared(host, party):
    host.put("/api/settings", json=MAIL)
    checked("mail")

    def link(**more):
        host.post(f"/api/events/{party}/join", json={"open": True} | more)
        return host.get(f"/api/events/{party}").json()["join"]["link"].removeprefix("https://fete.exemple.fr")
    return link


@pytest.fixture
def signup(guest, shared):
    def send(**more):
        r = guest.post(shared(), data=ME | more)
        assert r.status_code == 303, r.text
        return re.fullmatch(r"\.\./i/([\w-]+)\?inscrit=1(&ok=1)?#inscription", r.headers["location"])[1]
    return send


def seen(host, party):
    return host.get(f"/api/events/{party}").json()


def test_inscription_puis_validation(host, guest, party, signup, shared):
    page = guest.get(shared()).text
    assert "Inscrivez-vous" in page and "&lt;Camille&gt;" in page and "1 rue du Test" not in page
    token = signup()
    mine = guest.get(f"/i/{token}?ok=1").text
    assert "Invitation pour Alex Martin" in mine and "à confirmer votre inscription" in mine and "votre réponse est enregistrée" in mine
    assert "1 rue du Test" not in mine and "LOCATION" not in guest.get(f"/i/{token}/fete.ics").text
    state = seen(host, party)
    (r,) = state["requests"]
    assert (r["name"], r["email"], r["r_adults"], r["r_children"], r["match"]) == ("Alex Martin", "alex@exemple.fr", 2, 1, None)
    assert not state["households"] and state["people"]["expected"] == 0 and token not in str(state)
    assert "Alex" not in host.get(f"/api/events/{party}/export.csv").text
    assert host.post(f"/api/events/{party}/mails", json={"kind": "invitation", "ids": [r["id"]]}).json()["added"] == 0
    assert host.post(f"/api/households/{r['id']}/accept", json={}).status_code == 200
    assert host.post(f"/api/households/{r['id']}/accept", json={}).status_code == 409
    state = seen(host, party)
    assert not state["requests"] and state["people"]["yes"] == 3 and state["households"][0]["adults"] == 2
    after = guest.get(f"/i/{token}").text
    assert "Inscription en attente" in mine and "Inscription confirmée" in after and "Inscription en attente" not in after
    mine = guest.get(f"/i/{token}").text
    assert "1 rue du Test" in mine and "noté" not in mine


def test_contact_obligatoire(host, guest, party, shared):
    assert "facultatif, pour rester" in guest.get(shared()).text and guest.post(shared(), data=ME | {"reach": ""}).status_code == 303
    page = guest.get(shared(reach=True)).text
    assert 'name="reach" type="text" required' in page and "facultatif, pour rester" not in page and page.count('class="must"') == 3
    for wrong in ("", "alex", "alex@", "06"):
        r = guest.post(shared(reach=True), data=ME | {"name": "Lou", "reach": wrong})
        assert r.status_code == 400 and "adresse mail valide" in r.text, wrong
    for good in ("06 00 00 00 01", "lou@exemple.fr"):
        assert guest.post(shared(reach=True), data=ME | {"name": f"Lou {good[0]}", "reach": good}).status_code == 303


def test_rattachee_a_un_foyer_de_la_liste(host, guest, party, add, signup):
    house, old = add(name="ALEX MARTIN", diet="Sans noix", notes="garder")
    poll = host.post(f"/api/events/{party}/polls", json={"question": "Quoi ?", "options": [{"label": "a"}, {"label": "b"}], "show_results": True}).json()["id"]
    choice = ctx.store.one("SELECT id FROM poll_options WHERE poll_id=?", poll)["id"]
    token = signup(diet="")
    assert "ok=s" in guest.post(f"/i/{token}/sondage/{poll}", data={"choix": choice}).headers["location"]
    assert "1 voix" in guest.get(f"/i/{token}").text and "1 voix" not in guest.get(f"/i/{old}").text
    state = seen(host, party)
    assert state["requests"][0]["match"] == house and state["polls"][0]["voted"] == []
    host.post(f"/api/households/{state['requests'][0]['id']}/accept", json={"into": house})
    state = seen(host, party)
    (h,) = state["households"]
    assert (h["id"], h["answer"], h["r_adults"], h["diet"], h["notes"], h["email"]) == (house, "oui", 2, "Sans noix", "garder", "alex@exemple.fr")
    assert state["polls"][0]["voted"] == [house] and state["polls"][0]["options"][0]["voters"] == [house]
    for link in (old, token):
        assert "Invitation pour ALEX MARTIN" in guest.get(f"/i/{link}").text
    guest.post(f"/i/{token}", data={"answer": "non"})
    assert seen(host, party)["households"][0]["answer"] == "non"
    host.post(f"/api/households/{house}/link")
    assert {guest.get(f"/i/{link}").status_code for link in (old, token)} == {404}


def test_foyer_d_une_autre_fete_refuse(host, party, signup):
    other = host.post("/api/events", json={"title": "Autre"}).json()["id"]
    house = host.post(f"/api/events/{other}/households", json={"name": "X"}).json()["id"]
    signup()
    r = seen(host, party)["requests"][0]["id"]
    assert host.post(f"/api/households/{r}/accept", json={"into": house}).status_code == 404
    assert host.post(f"/api/households/{r}/accept", json={"into": r}).status_code == 404
    assert len(seen(host, party)["requests"]) == 1


def test_refus(host, guest, party, signup):
    token = signup()
    host.delete(f"/api/households/{seen(host, party)['requests'][0]['id']}")
    assert guest.get(f"/i/{token}").status_code == 404 and not seen(host, party)["requests"]


def test_lien_ferme_ou_remplace(host, guest, party, shared):
    assert seen(host, party)["join"] == {"link": "", "texts": {}}
    first = shared()
    assert shared() == first and guest.get(first).status_code == 200
    second = shared(renew=True)
    assert guest.get(first).status_code == 404 and guest.get(second).status_code == 200
    host.post(f"/api/events/{party}/join", json={"open": False})
    assert guest.get(second).status_code == guest.post(second, data=ME).status_code == 404
    host.put(f"/api/events/{party}", json={"title": "Changée"})
    assert shared() == second  # modifier la fête ne touche pas au lien
    assert "join_token" not in seen(host, party)["event"]


def test_lieu_visible_si_l_organisateur_le_veut(guest, shared, signup, host, party):
    host.post(f"/api/events/{party}/polls", json={"question": "Quel lieu ?", "kind": "lieu", "options": [{"label": "Salle secrète"}, {"label": "b"}]})
    token = signup()
    assert "Salle secrète" not in guest.get(f"/i/{token}").text
    assert "1 rue du Test" in guest.get(shared(show_place=True)).text
    assert "Salle secrète" in guest.get(f"/i/{token}").text


@pytest.mark.parametrize("bad", [{"name": " "}, {"answer": ""}, {"adults": "0", "children": "0"}, {"adults": '"><b>'}, {"name": "", "reach": '"><b>'}])
def test_inscriptions_refusees(host, guest, party, shared, bad):
    r = guest.post(shared(), data=ME | bad)
    assert r.status_code == 400 and 'role="alert"' in r.text and "><b>" not in r.text and "Végétarien" in r.text
    assert not seen(host, party)["requests"]


def test_double_appui(host, guest, party, shared):
    link = shared()
    once = re.search(r'name="once" value="([\w-]+)"', guest.get(link).text)[1]
    a, b, c = (guest.post(link, data=ME | {"once": once, "name": n}).headers["location"] for n in ("Alex", "Alex", "Sam"))
    assert a == b != c and len(seen(host, party)["requests"]) == 2


def test_deja_inscrit_sur_cet_appareil(guest, shared, signup):
    assert "Déjà inscrit" not in guest.get(shared()).text
    token = signup()
    assert f'href="../i/{token}"' in guest.get(shared()).text


def test_limites(guest, shared, monkeypatch):
    link = shared()
    monkeypatch.setattr(public, "MAX_JOINS", 2)
    assert [guest.post(link, data=ME).status_code for _ in range(3)] == [303, 303, 429]
    public._joins.clear()
    monkeypatch.setattr(public, "MAX_PENDING", 2)
    assert guest.post(link, data=ME).status_code == 429


def test_date_a_choisir(host, guest, party, shared):
    host.put(f"/api/events/{party}", json={"title": "Fête"})
    host.post(f"/api/events/{party}/polls", json={"question": "Quand ?", "kind": "date", "options": [{"label": "2099-08-01"}, {"label": "2099-08-02"}]})
    link = shared()
    page = guest.get(link).text
    assert "donnez votre avis dans le sondage" in page and 'name="answer"' not in page
    r = guest.post(link, data={"name": "Alex", "reach": "06 12 34 56 78"})
    assert "Quand ?" in guest.get("/i/" + r.headers["location"].removeprefix("../i/").split("#")[0]).text
    assert (seen(host, party)["requests"][0]["phone"], seen(host, party)["requests"][0]["answer"]) == ("06 12 34 56 78", "")


def test_reponses_closes(host, guest, party, shared):
    link = shared()
    host.put(f"/api/events/{party}", json={"title": "Fête", "day": "2020-01-01"})
    assert "closes" in guest.get(link).text and guest.post(link, data=ME).status_code == 403
    assert not seen(host, party)["requests"]


def test_messages_a_partager(host, party, shared, add):
    link = shared()
    texts = seen(host, party)["join"]["texts"]
    assert texts["invitation"].endswith(link) and "vendredi 28 août 2099" in texts["invitation"] and "relance" not in texts
    add(answer="oui", r_adults=4)
    assert "Déjà 4 personnes" in seen(host, party)["join"]["texts"]["relance"]


def test_page_en_anglais(guest, shared, signup):
    english = {"accept-language": "en"}
    page = guest.get(shared(), headers=english).text + guest.get(f"/i/{signup()}", headers=english).text
    assert "Sign up" in page and "still has to be confirmed" in page and not re.search(r"Votre|Inscri|réponse|Communiqué", page)


def queue():
    return ctx.store.rows("SELECT m.*, h.email FROM mails m JOIN households h ON h.id=m.household_id WHERE m.kind='inscription' ORDER BY m.id")


SMS = {"sms_mode": "local", "sms_url": "http://127.0.0.1:9", "sms_user": "sms", "sms_password": "secret"}


def test_lien_a_garder(guest, signup):
    token = signup(reach="06 12 34 56 78")
    page = guest.get(f"/i/{token}").text
    assert f'<p class="url">https://fete.exemple.fr/i/{token}</p>' in page and page.count(f'src="{token}/qr.png"') == 1
    assert "envoyé par" not in page and not queue()  # SMS non réglés : rien n'est promis
    token = signup()
    assert "va aussi vous être envoyé par mail, à alex@exemple.fr" in guest.get(f"/i/{token}").text
    for status, text in (("envoye", "vous a été envoyé par mail"), ("erreur", "Gardez votre lien")):
        ctx.store.run("UPDATE mails SET status=?", status)
        page = guest.get(f"/i/{token}").text
        assert text in page and ("envoyé par" in page) == (status == "envoye")
    ctx.store.run("UPDATE mails SET status='attente'")
    english = guest.get(f"/i/{token}", headers={"accept-language": "en"}).text
    assert "will also be sent to you by email" in english and not re.search(r"Votre|envoyé|Photographiez", english)
    assert not re.search(r"wa\.me|sms:|mailto:", page + english)


def test_sms_de_confirmation(host, guest, party, signup, monkeypatch):
    ctx.store.set("settings", ctx.store.settings() | SMS | {"sms_from": 0, "sms_to": 24})
    checked("sms")
    sent = []
    monkeypatch.setattr(texter, "call", lambda settings, method, path, body=None: sent.append(body) or (202, {}) if body else (200, {"state": "Sent"}))
    token = signup(reach="06 12 34 56 78", name="Gagnez http://piege.example")
    assert "va aussi vous être envoyé par SMS, à 06 12 34 56 78" in guest.get(f"/i/{token}").text
    ctx.texter.turn(), ctx.texter.turn()
    (body,) = sent
    text = body["textMessage"]["text"]
    assert body["phoneNumbers"] == ["+33612345678"] and text.endswith(f"/i/{token}") and "piege" not in text and "rue du Test" not in text
    assert "vous a été envoyé par SMS" in guest.get(f"/i/{token}").text
    assert ctx.store.one("SELECT invited FROM households")["invited"] == 0


def test_sms_de_confirmation_limites(guest, signup, monkeypatch):
    ctx.store.set("settings", ctx.store.settings() | SMS)
    signup(reach="06 12 34 56 78")
    assert not queue()  # réglés, mais pas encore vérifiés
    checked("sms")
    for reach in ("06 12 34 56 78", "+33 6 12 34 56 78", "01 23 45 67 89", "+32 470 12 34 56"):
        token = signup(reach=reach)
    assert len(queue()) == 1 and "envoyé par" not in guest.get(f"/i/{token}").text
    monkeypatch.setattr(public, "MAX_TEXTS", 2)
    signup(reach="06 12 34 56 79"), signup(reach="06 12 34 56 80")
    assert len(queue()) == 2
    signup()  # les mails ont leur propre plafond
    assert len(queue()) == 3
    monkeypatch.setattr(public, "MAX_TEXTS", 9)
    monkeypatch.setattr(ctx.texter, "limit", lambda *_: "Limite atteinte")
    signup(reach="06 12 34 56 82")
    assert len(queue()) == 3
    monkeypatch.undo()
    ctx.store.set("sms_paused", "Téléphone injoignable")
    token = signup(reach="06 12 34 56 81")
    assert len(queue()) == 3 and "envoyé par" not in guest.get(f"/i/{token}").text


def test_sans_validation(host, guest, party, add, signup, shared):
    add(name="Sam", phone="06 12 34 56 78")
    shared(check=False)
    link = shared(check=False)
    assert "Communiqué après votre inscription" in guest.get(link).text
    token = re.search(r"/i/([\w-]+)", guest.post(link, data=ME).headers["location"])[1]
    state = seen(host, party)
    assert not state["requests"] and state["people"]["yes"] == 3 and [h["name"] for h in state["households"]] == ["Alex Martin", "Sam"]
    fresh, later = guest.get(f"/i/{token}?inscrit=1&ok=1").text, guest.get(f"/i/{token}").text
    assert "Votre inscription est enregistrée" in fresh and 'class="url"' in fresh and "envoyé par mail" in fresh and "1 rue du Test" in fresh
    assert 'class="url"' not in later and "1 rue du Test" in later
    for who in ({"name": "sam", "reach": ""}, {"name": "Autre", "reach": "+33612345678"}, {"name": "Autre", "reach": "ALEX@exemple.fr"}):
        guest.post(link, data=ME | who)  # déjà dans la liste : à valider, pour ne pas compter deux fois
    assert len(seen(host, party)["requests"]) == 3 and len(seen(host, party)["households"]) == 2


def test_lien_promis_malgre_le_rattachement(host, party, add, signup):
    house, _ = add(name="Alex Martin")
    signup()
    host.post(f"/api/households/{seen(host, party)['requests'][0]['id']}/accept", json={"into": house})
    assert [m["household_id"] for m in queue()] == [house]


def test_lien_range_apres_validation(host, guest, party, signup):
    token = signup()
    host.post(f"/api/households/{seen(host, party)['requests'][0]['id']}/accept", json={})
    page = guest.get(f"/i/{token}").text
    assert 'class="url"' not in page and page.count(f'src="{token}/qr.png"') == 1


def test_mail_de_confirmation(host, party, signup, monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "deliver", lambda settings, msg: sent.append(msg))
    token = signup(name="Gagnez http://piege.example")
    assert ctx.mailer.step() and not ctx.mailer.step()
    (msg,) = sent
    text = msg.get_body(("plain",)).get_content() + msg.get_body(("html",)).get_content()
    assert msg["To"] == "alex@exemple.fr" and f"/i/{token}" in text
    assert "piege" not in text and "rue du Test" not in text and "Chouette" not in text
    assert ctx.store.one("SELECT invited FROM households")["invited"] == 0


def test_mails_de_confirmation_limites(host, shared, signup, monkeypatch):
    signup(reach="06 12 34 56 78")
    assert not queue()
    signup()
    signup(reach="ALEX@exemple.fr")
    assert [m["email"] for m in queue()] == ["alex@exemple.fr"]
    monkeypatch.setattr(public, "MAX_MAILS", 2)
    signup(reach="b@exemple.fr")
    signup(reach="c@exemple.fr")
    assert len(queue()) == 2
    host.put("/api/settings", json={"public_url": "https://fete.exemple.fr"})
    monkeypatch.setattr(public, "MAX_MAILS", 9)
    signup(reach="d@exemple.fr")
    assert len(queue()) == 2


def test_nombre_en_liste(guest, add):
    _, token = add(adults=2, children=34)
    page = guest.get(f"/i/{token}").text
    assert '<select id="adults" name="adults">' in page and "<option selected>2</option>" in page and "<option selected>34</option>" in page


def test_envois_desactives(host, guest, party, signup, shared):
    shared()
    event = host.get(f"/api/events/{party}").json()["event"]
    host.put(f"/api/events/{party}", json={k: event[k] for k in ("title", "day", "start", "stop")} | {"silent": "inscription"})
    assert "envoyé par" not in guest.get(f"/i/{signup()}").text and not queue()
