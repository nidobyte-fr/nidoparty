"""Envoi des mails, un par un, par le serveur SMTP de l'organisateur."""

from __future__ import annotations

import logging
import os
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from . import pages, polls

PAUSE = float(os.environ.get("NIDOFETE_MAIL_PAUSE", "4"))  # secondes entre deux mails, pour ne pas passer pour un expéditeur de masse
RETRIES = (60, 600)


class MailError(Exception):
    def __init__(self, text, retry=False):
        super().__init__(text)
        self.retry = retry


def link(settings, house):
    return f"{settings['public_url']}/i/{house['token']}" if settings["public_url"] else ""


def ready(settings):
    return bool(settings["smtp_host"] and settings["from_email"])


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
            raise MailError("Adresse refusée par le serveur de mail" if code >= 500 else "Adresse refusée pour le moment", retry=code < 500) from err
        except smtplib.SMTPResponseException as err:
            raise MailError(f"Mail refusé par le serveur (code {err.smtp_code})", retry=400 <= err.smtp_code < 500) from err
        except (OSError, smtplib.SMTPException, ValueError) as err:
            raise MailError("Envoi interrompu, peut-être reçu") from err
    finally:
        try:
            smtp.quit()
        except (OSError, smtplib.SMTPException):
            smtp.close()


class Mailer:
    def __init__(self, store):
        self.store, self.wake, self.stopping = store, threading.Event(), threading.Event()
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self._loop, daemon=True, name="mails")
        self.thread.start()

    def stop(self):
        self.stopping.set()
        self.wake.set()
        if self.thread:
            self.thread.join(30)

    def _loop(self):
        while not self.stopping.is_set():
            self.wake.clear()
            try:
                sent = self.step()
            except Exception:
                logging.exception("Envoi des mails")
                sent = False
            if sent:
                self.stopping.wait(PAUSE)
            else:
                self.wake.wait(30)

    def step(self):
        """Traite un mail en attente ; False s'il n'y en a pas."""
        store = self.store
        with store.lock:
            row = store.one("SELECT * FROM mails WHERE status='attente' AND next_try<=? ORDER BY id LIMIT 1", time.time())
            if not row:
                return False
            store.update("mails", row["id"], status="encours", updated=time.time())
            house = store.one("SELECT * FROM households WHERE id=?", row["household_id"])
            event = store.one("SELECT * FROM events WHERE id=?", house["event_id"])
            settings = store.settings()
            questions = [p["question"] for p in polls.waiting(polls.load(store, event["id"], open_only=True), house["id"])] if row["kind"] == "sondage" else []
        status, message, later = "envoye", "", 0
        try:
            if not house["email"] or not ready(settings) or not settings["public_url"]:
                raise MailError("Adresse mail ou réglages d'envoi manquants")
            if row["kind"] == "rappel" and house["answer"]:
                raise MailError("Réponse reçue entre-temps, rappel non envoyé")
            if row["kind"] == "sondage" and not questions:
                raise MailError("Vote reçu ou sondage clos entre-temps, mail non envoyé")
            deliver(settings, build(settings, house["email"], *pages.mail(event, house, row["kind"], link(settings, house), questions)))
        except MailError as err:
            status, message = "erreur", str(err)
            if err.retry and row["tries"] < len(RETRIES):
                status, later = "attente", time.time() + RETRIES[row["tries"]]
            logging.warning("Mail %s : %s", row["id"], err)  # sans nom ni adresse
        except Exception:
            logging.exception("Mail %s", row["id"])
            status, message = "erreur", "Erreur inattendue, voir le journal"
        with store.lock:
            store.update("mails", row["id"], status=status, message=message, next_try=later, tries=row["tries"] + 1, updated=time.time())
            if status == "envoye" and row["kind"] != "sondage":
                store.update("households", house["id"], **{"reminded" if row["kind"] == "rappel" else "invited": time.time()})
        return True
