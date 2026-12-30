import smtplib
import socketserver
import threading
import time
from email import message_from_bytes, policy

import pytest

from app import ctx, mailer, pages
from tests.conftest import MAIL, checked


class Handler(socketserver.StreamRequestHandler):
    """Faux serveur SMTP local : aucun mail ne sort des tests."""

    def handle(self):
        say = lambda t: self.wfile.write(t.encode() + b"\r\n")  # noqa: E731
        say("220 test")
        while line := self.rfile.readline():
            verb = line[:4].upper()
            if verb == b"DATA":
                say("354 go")
                data = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    data += part[1:] if part.startswith(b"..") else part
                self.server.seen.append(data)
                say("250 ok")
            elif verb == b"RCPT":
                say(self.server.rcpt)
            elif verb == b"QUIT":
                say("221 bye")
                return
            else:
                say("250 ok")


@pytest.fixture
def smtp():
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler) as server:
        server.seen, server.rcpt = [], "250 ok"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server
        server.shutdown()


@pytest.fixture
def ready(host, smtp):
    body = MAIL | {"smtp_host": "127.0.0.1", "smtp_port": smtp.server_address[1], "smtp_security": "none", "smtp_user": ""}
    assert host.put("/api/settings", json=body).status_code == 200
    checked("mail")


def send(host, party, kind, *ids):
    return host.post(f"/api/events/{party}/mails", json={"kind": kind, "ids": ids})


def last(house):
    return ctx.store.one("SELECT * FROM mails WHERE household_id=? ORDER BY id DESC", house)


def test_invitation_puis_rappel(host, guest, add, party, smtp, ready):
    house, token = add(email="invite@exemple.fr")
    silent, _ = add(name="Sans adresse")
    assert send(host, party, "invitation", house, silent, 999).json() == {"added": 1, "skipped": 2}
    assert send(host, party, "invitation", house).json()["added"] == 0  # double clic
    assert ctx.mailer.step() and not ctx.mailer.step()
    msg = message_from_bytes(smtp.seen[0], policy=policy.default)
    assert msg["To"] == "invite@exemple.fr" and msg["Subject"] == "Invitation : Les 40 ans de <Camille>" and msg["From"] == "Camille <camille@exemple.fr>"
    text, html = (msg.get_body((k,)).get_content() for k in ("plain", "html"))
    assert f"https://fete.exemple.fr/i/{token}" in text and f'href="https://fete.exemple.fr/i/{token}"' in html and "<Camille>" not in html
    assert host.get(f"/api/events/{party}").json()["households"][0]["mail"]["status"] == "envoye"
    assert send(host, party, "rappel", house).json()["added"] == 0  # trop tôt
    ctx.store.update("households", house, invited=time.time() - 4 * 86400)
    assert send(host, party, "rappel", house).json()["added"] == 1
    guest.post(f"/i/{token}", data={"answer": "non"})
    ctx.mailer.step()
    assert last(house)["status"] == "erreur" and len(smtp.seen) == 1  # a répondu entre-temps


def test_adresse_refusee(host, add, party, smtp, ready):
    house, _ = add(email="invite@exemple.fr")
    smtp.rcpt = "550 inconnu"
    send(host, party, "invitation", house)
    ctx.mailer.step()
    assert last(house)["status"] == "erreur" and "refusée" in last(house)["message"]
    smtp.rcpt = "450 plus tard"
    send(host, party, "invitation", house)
    ctx.mailer.step()
    assert last(house)["status"] == "attente" and last(house)["next_try"] > time.time()
    assert host.delete(f"/api/events/{party}/mails").json() == {"cancelled": 1}


def test_coupure_pendant_l_envoi_sans_doublon(host, add, party, ready, monkeypatch):
    house, _ = add(email="invite@exemple.fr")

    def cut(*_):
        raise smtplib.SMTPServerDisconnected("coupé")
    monkeypatch.setattr(smtplib.SMTP, "send_message", cut)
    send(host, party, "invitation", house)
    ctx.mailer.step()
    assert last(house)["status"] == "erreur" and not ctx.mailer.step()


def test_starttls_absent_n_envoie_rien(host, add, party, smtp, ready):
    house, _ = add(email="invite@exemple.fr")
    ctx.store.set("settings", ctx.store.settings() | {"smtp_security": "starttls"})
    send(host, party, "invitation", house)
    ctx.mailer.step()
    assert last(house)["status"] == "erreur" and not smtp.seen


def test_essai_et_reglages_manquants(host, add, party, smtp, ready):
    assert host.post("/api/settings/test", json={"to": "moi@exemple.fr"}).status_code == 200 and len(smtp.seen) == 1
    assert host.post("/api/settings/test", json={"to": "a@exemple.fr\nBcc: b@exemple.fr"}).status_code == 422
    house, _ = add(email="invite@exemple.fr")
    ctx.store.set("settings", {})
    assert send(host, party, "invitation", house).status_code == 400


def test_objet_sans_retour_a_la_ligne():
    msg = mailer.build(MAIL, "a@exemple.fr", "Titre\nBcc: x@exemple.fr", "texte")
    assert msg["Subject"] == "Titre Bcc: x@exemple.fr" and msg["Bcc"] is None


def test_mail_de_sondage(host, guest, add, party, smtp, ready):
    house, token = add(email="invite@exemple.fr")
    assert send(host, party, "sondage", house).status_code == 400  # aucun sondage ouvert
    poll = host.post(f"/api/events/{party}/polls", json={"question": "Quel lieu ?", "kind": "lieu", "options": [{"label": "Jardin"}, {"label": "Salle"}]}).json()["id"]
    assert send(host, party, "sondage", house).json()["added"] == 1
    ctx.mailer.step()
    text = message_from_bytes(smtp.seen[0], policy=policy.default).get_body(("plain",)).get_content()
    assert "Quel lieu ?" in text and token in text
    seen = host.get(f"/api/events/{party}").json()["households"][0]
    assert seen["invited"] == 0 and seen["asked"] > 0  # l'invitation reste à envoyer
    assert send(host, party, "sondage", house).json()["added"] == 0  # trop tôt
    ctx.store.run("UPDATE mails SET updated=0")
    assert send(host, party, "sondage", house).json()["added"] == 1
    guest.post(f"/i/{token}/sondage/{poll}", data={"choix": "0"})
    ctx.mailer.step()
    assert last(house)["status"] == "erreur" and len(smtp.seen) == 1  # a voté entre-temps


def test_mail_a_un_seul_foyer(host, add, party, smtp, ready):
    house, token = add(email="invite@exemple.fr", answer="oui")
    link = f"https://fete.exemple.fr/i/{token}"
    body = {"kind": "invitation", "text": f"Salut <Zoé> !\nC'est ici : {link}"}
    assert host.post(f"/api/households/{house}/mail", json=body).status_code == 200
    (seen,) = smtp.seen
    assert last(house)["status"] == "envoye" and last(house)["channel"] == "mail" and ctx.store.one("SELECT invited FROM households")["invited"] > 0
    assert host.post(f"/api/households/{house}/mail", json=body | {"text": " "}).status_code == 422
    host.put("/api/settings", json=MAIL)  # réglages changés : un nouvel essai est demandé
    assert host.post(f"/api/households/{house}/mail", json=body).status_code == 400 and len(smtp.seen) == 1


def test_texte_relu_dans_le_mail():
    event = {"title": "Fête", "theme": "nuit", "lang": "fr"}
    subject, text, html = pages.letter(event, "invitation", "Salut <Zoé> !\nhttps://x.fr/i/a", "https://x.fr/i/a")
    assert subject == "Invitation : Fête" and text.startswith("Salut <Zoé>") and "&lt;Zoé&gt;" in html and '<a href="https://x.fr/i/a"' in html


def test_mail_a_un_seul_foyer_refuse(host, add, party, smtp, ready):
    house, _ = add(email="invite@exemple.fr")
    empty, _ = add(name="Sans adresse")
    body = {"kind": "rappel", "text": "Bonjour"}
    assert host.post(f"/api/households/{empty}/mail", json=body).status_code == 400
    smtp.rcpt = "550 non"
    assert host.post(f"/api/households/{house}/mail", json=body).status_code == 400
    assert ctx.store.one("SELECT reminded FROM households WHERE id=?", house)["reminded"] == 0 and host.get("/api/state").json()["mail"]["state"] == "ok"


def test_envois_desactives_pour_une_fete(host, add, party, smtp, ready):
    house, _ = add(email="alex@exemple.fr")
    assert send(host, party, "invitation", house).json()["added"] == 1
    assert host.put(f"/api/events/{party}", json={"title": "Fête", "silent": "invitation inscription"}).status_code == 200
    assert last(house) is None  # ce qui attendait est annulé
    assert send(host, party, "invitation", house).status_code == 400
    assert host.post(f"/api/households/{house}/mail", json={"kind": "invitation", "text": "Bonjour"}).status_code == 400
    assert send(host, party, "rappel", house).json()["added"] == 1  # les autres envois restent permis
    assert host.put(f"/api/events/{party}", json={"title": "Fête", "silent": "invitation"}).status_code == 200 and last(house)["kind"] == "rappel"
    assert host.put(f"/api/events/{party}", json={"title": "Fête", "silent": "invitation rappel"}).status_code == 200 and last(house) is None
    assert host.put(f"/api/events/{party}", json={"title": "Fête", "silent": "autre"}).status_code == 422
    ctx.store.insert("mails", household_id=house, kind="invitation", channel="mail", status="attente", created=1, updated=1)
    ctx.mailer.step()
    assert last(house)["status"] == "erreur" and "désactivé" in last(house)["message"] and not smtp.seen
