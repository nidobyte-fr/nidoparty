"""Un envoi automatique ne sert que si un essai a réussi avec les réglages actuels."""

import pytest

from app import ctx, mailer, texter
from tests.conftest import MAIL

SMS = MAIL | {"sms_mode": "local", "sms_url": "http://192.168.1.9:8080", "sms_user": "sms", "sms_password": "secret"}


@pytest.fixture
def state(host):
    return lambda channel: host.get("/api/state").json()[channel]


def test_mail_verifie_puis_modifie_puis_en_panne(host, state, monkeypatch):
    assert state("mail")["state"] == ""
    host.put("/api/settings", json=MAIL)
    assert state("mail")["state"] == "essai" and not host.get("/api/state").json()["mail_ready"]
    monkeypatch.setattr(mailer, "deliver", lambda *_: None)
    assert host.post("/api/settings/test", json={"to": "moi@exemple.fr"}).status_code == 200
    assert state("mail")["state"] == "ok" and host.get("/api/state").json()["mail_ready"]
    host.put("/api/settings", json=MAIL | {"from_name": "Autre nom"})
    assert state("mail")["state"] == "ok"
    host.put("/api/settings", json=MAIL | {"smtp_password": "autre"})
    assert state("mail")["state"] == "essai"

    def refuse(*_):
        raise mailer.MailError("Identifiant ou mot de passe refusé par le serveur de mail")
    monkeypatch.setattr(mailer, "deliver", refuse)
    assert host.post("/api/settings/test", json={"to": "moi@exemple.fr"}).status_code == 400
    assert (state("mail")["state"], state("mail")["reason"]) == ("panne", "Identifiant ou mot de passe refusé par le serveur de mail")


def test_un_envoi_rate_met_en_panne_puis_un_envoi_reussi_retablit(host, add, party, state, monkeypatch):
    host.put("/api/settings", json=MAIL)
    monkeypatch.setattr(mailer, "deliver", lambda *_: None)
    host.post("/api/settings/test", json={"to": "moi@exemple.fr"})
    faults = [mailer.MailError("Adresse refusée par le serveur de mail", server=False), mailer.MailError("Serveur de mail injoignable : vérifiez l'adresse et le port", retry=True)]

    def fail(*_):
        raise faults.pop(0)
    monkeypatch.setattr(mailer, "deliver", fail)
    for name, seen in (("A", "ok"), ("B", "panne")):  # une mauvaise adresse n'accuse pas le serveur
        house, _ = add(name=name, email="x@exemple.fr")
        assert host.post(f"/api/events/{party}/mails", json={"kind": "invitation", "ids": [house]}).json()["added"] == 1
        ctx.mailer.step()
        assert state("mail")["state"] == seen
    assert host.post(f"/api/events/{party}/mails", json={"kind": "invitation", "ids": [house]}).status_code == 400
    monkeypatch.setattr(mailer, "deliver", lambda *_: None)
    ctx.store.run("UPDATE mails SET next_try=0")
    ctx.mailer.step()
    assert state("mail")["state"] == "ok"


@pytest.mark.parametrize("answer, wait, seen", [("Sent", 30, "ok"), ("Failed", 30, "panne"), ("Pending", 0, "panne")])
def test_sms_verifie_seulement_si_le_telephone_confirme(host, state, monkeypatch, answer, wait, seen):
    host.put("/api/settings", json=SMS)
    monkeypatch.setattr(texter, "TEST_WAIT", wait - 1)
    monkeypatch.setattr(texter, "call", lambda settings, method, path, body=None: (202, {}) if body else (200, {"state": answer}))
    ctx.store.set("sms_paused", "Téléphone injoignable")
    assert state("sms")["state"] == "panne"
    assert host.post("/api/settings/test-sms", json={"to": "0612345678"}).status_code == (200 if seen == "ok" else 400)
    assert state("sms")["state"] == seen and bool(state("sms")["paused"]) == (seen != "ok")
    host.put("/api/settings", json=SMS | {"sms_sim": 1})
    ctx.texter.resume()
    assert state("sms")["state"] == "essai" and not state("sms")["ready"]
