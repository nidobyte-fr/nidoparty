"""Envoi des mails, un par un, par le serveur SMTP de l'organisateur."""

from __future__ import annotations

import logging
import os
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from . import checks, pages, polls
from .worker import Worker

PAUSE = float(os.environ.get("NIDOPARTY_MAIL_PAUSE", "4"))  # secondes entre deux mails, pour ne pas passer pour un expéditeur de masse
RETRIES = (60, 600)


class MailError(Exception):
    def __init__(self, text, retry=False, server=True):
        super().__init__(text)
        self.retry, self.server = retry, server  # server : l'envoi lui-même est en cause, pas un destinataire


def link(settings, house):
    return f"{settings['public_url']}/i/{house['token']}" if settings["public_url"] else ""


def join_link(settings, event):
    return f"{settings['public_url']}/e/{event['join_token']}" if settings["public_url"] and event["join_token"] else ""


def ready(settings):
    return checks.filled(settings, "mail")


def build(settings, to, subject, text, html=None):
    msg = EmailMessage()
    msg["Subject"] = " ".join(subject.split())
    msg["From"] = formataddr((settings["from_name"], settings["from_email"]))
    msg["To"] = to
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=settings["from_email"].split("@")[1])
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


def deliver(settings, msg):
    """Envoie un mail. MailError.retry dit si un nouvel essai est sans risque de doublon."""
    host, port, me = settings["smtp_host"], settings["smtp_port"], settings["from_email"].split("@")[1]
    tls = ssl.create_default_context()
    try:
        if settings["smtp_security"] == "ssl":
            smtp = smtplib.SMTP_SSL(host, port, local_hostname=me, timeout=20, context=tls)
        else:
            smtp = smtplib.SMTP(host, port, local_hostname=me, timeout=20)
    except ssl.SSLError as err:
        raise MailError("Connexion chiffrée refusée : vérifiez le port, la sécurité et le certificat du serveur") from err
    except (OSError, smtplib.SMTPException) as err:
        raise MailError("Serveur de mail injoignable : vérifiez l'adresse et le port", retry=True) from err
    try:
        try:
            if settings["smtp_security"] == "starttls":
                smtp.starttls(context=tls)
            if settings["smtp_user"]:
                smtp.login(settings["smtp_user"], settings["smtp_password"])
        except smtplib.SMTPAuthenticationError as err:
            raise MailError("Identifiant ou mot de passe refusé par le serveur de mail") from err
        except (smtplib.SMTPNotSupportedError, ssl.SSLError) as err:
            raise MailError("Le serveur de mail n'accepte pas cette sécurité ou cette connexion") from err
        except (OSError, smtplib.SMTPException) as err:
            raise MailError("Connexion au serveur de mail interrompue", retry=True) from err
        try:
            smtp.send_message(msg)
        except smtplib.SMTPRecipientsRefused as err:
            code = max(c for c, _ in err.recipients.values())
            raise MailError("Adresse refusée par le serveur de mail" if code >= 500 else "Adresse refusée pour le moment", retry=code < 500, server=False) from err
        except smtplib.SMTPResponseException as err:
            raise MailError(f"Mail refusé par le serveur (code {err.smtp_code})", retry=400 <= err.smtp_code < 500) from err
        except (OSError, smtplib.SMTPException, ValueError) as err:
            raise MailError("Envoi interrompu, peut-être reçu") from err
    finally:
        try:
            smtp.quit()
        except (OSError, smtplib.SMTPException):
            smtp.close()


def context(store, row):
    """Foyer, fête et sondages en attente d'un message à envoyer."""
    house = store.one("SELECT * FROM households WHERE id=?", row["household_id"])
    event = store.one("SELECT * FROM events WHERE id=?", house["event_id"])
    questions = [p["question"] for p in polls.waiting(polls.load(store, event["id"], open_only=True), house["id"])] if row["kind"] == "sondage" else []
    return house, event, questions


def outdated(row, house, event, questions):
    if row["kind"] in event["silent"].split():
        return "Envoi désactivé pour cette fête"
    if row["kind"] == "rappel" and house["answer"]:
        return "Réponse reçue entre-temps, rappel non envoyé"
    if row["kind"] == "sondage" and not questions:
        return "Vote reçu ou sondage clos entre-temps, message non envoyé"
    return ""


def finish(store, row, status, message="", later=0):
    with store.lock:
        store.update("mails", row["id"], status=status, message=message, next_try=later, tries=row["tries"] + 1, updated=time.time())
        if status == "envoye" and row["kind"] not in ("sondage", "inscription"):
            store.update("households", row["household_id"], **{"reminded" if row["kind"] == "rappel" else "invited": time.time()})


class Mailer(Worker):
    name = "mails"

    def turn(self):
        if self.step():
            self.stopping.wait(PAUSE)
            return 0
        return self.IDLE

    def step(self):
        """Traite un mail en attente ; False s'il n'y en a pas."""
        store = self.store
        with store.lock:
            row = store.one("SELECT * FROM mails WHERE channel='mail' AND status='attente' AND next_try<=? ORDER BY id LIMIT 1", time.time())
            if not row:
                return False
            store.update("mails", row["id"], status="encours", updated=time.time())
            house, event, questions = context(store, row)
            settings = store.settings()
        status, message, later = "envoye", "", 0
        try:
            if not house["email"] or not ready(settings) or not settings["public_url"]:
                raise MailError("Adresse mail ou réglages d'envoi manquants", server=False)
            if late := outdated(row, house, event, questions):
                raise MailError(late, server=False)
            deliver(settings, build(settings, house["email"], *pages.mail(event, house, row["kind"], link(settings, house), questions)))
            checks.record(store, "mail", settings)
        except MailError as err:
            status, message = "erreur", str(err)
            if err.server:
                checks.record(store, "mail", settings, message)
            if err.retry and row["tries"] < len(RETRIES):
                status, later = "attente", time.time() + RETRIES[row["tries"]]
            logging.warning("Mail %s : %s", row["id"], err)  # sans nom ni adresse
        except Exception:
            logging.exception("Mail %s", row["id"])
            status, message = "erreur", "Erreur inattendue, voir le journal"
        finish(store, row, status, message, later)
        return True
