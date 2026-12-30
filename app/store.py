"""Base SQLite : fêtes, foyers, mails, budget et réglages."""

from __future__ import annotations

import contextlib
import json
import secrets
import sqlite3
import threading
import time

from . import sharing

# Toute somme d'argent de la fête est une dépense, à payer ou payée. Rattachée à une prestation (line_id), c'en est un paiement. Partagée
# (expense_for), elle compte dans les soldes dès que quelqu'un l'a payée, en avance l'argent ou
# collecte les parts pour la payer (payer_id, gather pour la collecte). Un remboursement va de payer_id à la personne d'expense_for ; declared : annoncé
# par l'invité, pas encore vérifié par l'organisateur.
EXPENSES = """(
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE, kind TEXT NOT NULL DEFAULT 'frais', label TEXT NOT NULL,
  amount INTEGER NOT NULL, day TEXT NOT NULL DEFAULT '', due TEXT NOT NULL DEFAULT '', paid INTEGER NOT NULL DEFAULT 1,
  payer_id INTEGER REFERENCES sharers(id) ON DELETE CASCADE, line_id INTEGER REFERENCES lines(id) ON DELETE SET NULL, declared INTEGER NOT NULL DEFAULT 0)"""
SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, day TEXT NOT NULL DEFAULT '', start TEXT NOT NULL DEFAULT '', stop TEXT NOT NULL DEFAULT '',
  place TEXT NOT NULL DEFAULT '', host TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '', message TEXT NOT NULL DEFAULT '',
  deadline TEXT NOT NULL DEFAULT '', close_after INTEGER NOT NULL DEFAULT 0, theme TEXT NOT NULL DEFAULT 'nuit',
  budget INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS households (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE, token TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL, grp TEXT NOT NULL DEFAULT '', adults INTEGER NOT NULL DEFAULT 1, children INTEGER NOT NULL DEFAULT 0,
  email TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', invite TEXT NOT NULL DEFAULT 'oui',
  answer TEXT NOT NULL DEFAULT '', r_adults INTEGER NOT NULL DEFAULT 0, r_children INTEGER NOT NULL DEFAULT 0, diet TEXT NOT NULL DEFAULT '',
  comment TEXT NOT NULL DEFAULT '', answered REAL NOT NULL DEFAULT 0, answered_by TEXT NOT NULL DEFAULT '',
  invited REAL NOT NULL DEFAULT 0, reminded REAL NOT NULL DEFAULT 0, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS households_event ON households(event_id);
-- Lien reçu à l'inscription, gardé quand l'inscription est rattachée à un foyer déjà dans la liste.
CREATE TABLE IF NOT EXISTS aliases (token TEXT PRIMARY KEY, household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS mails (
  id INTEGER PRIMARY KEY, household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE, kind TEXT NOT NULL, status TEXT NOT NULL,
  tries INTEGER NOT NULL DEFAULT 0, next_try REAL NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '', created REAL NOT NULL, updated REAL NOT NULL);
-- Un seul mail en route par foyer : un double clic n'envoie pas deux fois.
CREATE UNIQUE INDEX IF NOT EXISTS mails_pending ON mails(household_id) WHERE status IN ('attente','encours');
CREATE TABLE IF NOT EXISTS lines (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE, label TEXT NOT NULL, provider TEXT NOT NULL DEFAULT '',
  contact TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'idee', amount INTEGER NOT NULL DEFAULT 0, per_person INTEGER NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT '', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS quotes (
  id INTEGER PRIMARY KEY, line_id INTEGER NOT NULL REFERENCES lines(id) ON DELETE CASCADE, provider TEXT NOT NULL, contact TEXT NOT NULL DEFAULT '',
  amount INTEGER NOT NULL DEFAULT 0, per_person INTEGER NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '', chosen INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS polls (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE, question TEXT NOT NULL, kind TEXT NOT NULL,
  multiple INTEGER NOT NULL DEFAULT 1, show_results INTEGER NOT NULL DEFAULT 0, closed INTEGER NOT NULL DEFAULT 0, winner INTEGER, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS poll_options (
  id INTEGER PRIMARY KEY, poll_id INTEGER NOT NULL REFERENCES polls(id) ON DELETE CASCADE, label TEXT NOT NULL, rank INTEGER NOT NULL DEFAULT 0);
-- Un bulletin sans voix veut dire « aucun choix ne convient ».
CREATE TABLE IF NOT EXISTS ballots (
  poll_id INTEGER NOT NULL REFERENCES polls(id) ON DELETE CASCADE, household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  voted REAL NOT NULL, PRIMARY KEY (poll_id, household_id));
CREATE TABLE IF NOT EXISTS votes (
  option_id INTEGER NOT NULL REFERENCES poll_options(id) ON DELETE CASCADE, household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE,
  PRIMARY KEY (option_id, household_id));
CREATE TABLE IF NOT EXISTS sharers (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  household_id INTEGER UNIQUE REFERENCES households(id) ON DELETE SET NULL, name TEXT NOT NULL, parts INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS expenses """ + EXPENSES + """;
CREATE TABLE IF NOT EXISTS expense_for (
  expense_id INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE, sharer_id INTEGER NOT NULL REFERENCES sharers(id) ON DELETE CASCADE,
  PRIMARY KEY (expense_id, sharer_id));
-- SMS confiés à la passerelle, pour tenir les limites : une empreinte du numéro, jamais le numéro.
CREATE TABLE IF NOT EXISTS sms_log (ref TEXT PRIMARY KEY, at REAL NOT NULL, parts INTEGER NOT NULL, who TEXT NOT NULL);
-- Réponses à annoncer à l'organisateur.
CREATE TABLE IF NOT EXISTS alerts (household_id INTEGER PRIMARY KEY REFERENCES households(id) ON DELETE CASCADE, at REAL NOT NULL);
-- Image de la fête, en JPEG ; events.picture en garde l'empreinte.
CREATE TABLE IF NOT EXISTS pictures (event_id INTEGER PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
# Colonnes ajoutées après la première version : (table, colonne, définition).
ADDED = [("events", "show_shares", "INTEGER NOT NULL DEFAULT 0"), ("events", "sms_text", "TEXT NOT NULL DEFAULT ''"),
         ("events", "lang", "TEXT NOT NULL DEFAULT 'fr'"),
         ("events", "ask", "TEXT NOT NULL DEFAULT ''"), ("events", "picture", "TEXT NOT NULL DEFAULT ''"),
         ("events", "join_token", "TEXT NOT NULL DEFAULT ''"), ("events", "join_open", "INTEGER NOT NULL DEFAULT 0"),
         ("events", "join_place", "INTEGER NOT NULL DEFAULT 0"), ("events", "end_day", "TEXT NOT NULL DEFAULT ''"), ("events", "notify", "INTEGER NOT NULL DEFAULT 1"),
         ("events", "frame", "TEXT NOT NULL DEFAULT ''"), ("polls", "groups", "TEXT NOT NULL DEFAULT '[]'"), ("events", "join_check", "INTEGER NOT NULL DEFAULT 1"), ("events", "join_reach", "INTEGER NOT NULL DEFAULT 0"), ("households", "pending", "INTEGER NOT NULL DEFAULT 0"), ("households", "accepted", "INTEGER NOT NULL DEFAULT 0"),
         ("expenses", "gather", "INTEGER NOT NULL DEFAULT 0"), ("mails", "channel", "TEXT NOT NULL DEFAULT 'mail'"), ("mails", "ref", "TEXT NOT NULL DEFAULT ''"),
         ("sharers", "pay_to", "TEXT NOT NULL DEFAULT ''"), ("sharers", "pay_url", "TEXT NOT NULL DEFAULT ''"),
         ("events", "sharing", "INTEGER NOT NULL DEFAULT 0"), ("sharers", "host", "INTEGER NOT NULL DEFAULT 0"), ("expense_for", "parts", "INTEGER NOT NULL DEFAULT 0"),
         ("events", "lodging", "INTEGER NOT NULL DEFAULT 0"), ("events", "lodging_town", "TEXT NOT NULL DEFAULT ''"), ("events", "lodging_list", "TEXT NOT NULL DEFAULT ''"),
         ("events", "lodging_gites", "TEXT NOT NULL DEFAULT ''"), ("events", "lodging_join", "INTEGER NOT NULL DEFAULT 0"), ("events", "silent", "TEXT NOT NULL DEFAULT ''"), ("sharers", "pay_pal", "TEXT NOT NULL DEFAULT ''"),
         *(("events", name, "TEXT NOT NULL DEFAULT ''") for name in sharing.WAYS)]
KINDS = ("inscription", "invitation", "rappel", "sondage")  # ce que l'appli peut envoyer aux invités
# ask : titre du champ libre de la réponse. join_* : lien commun d'inscription (join_check : l'organisateur valide chaque inscription ; join_reach : téléphone ou adresse mail exigé). pending : inscription que l'organisateur n'a pas encore validée. accepted : il l'a validée, l'invité le lit sur sa page.
# end_day : dernier jour, vide si la fête tient sur un jour. silent : ce que l'appli n'envoie pas aux invités, parmi KINDS (notify, jusqu'à la 0.6.8, coupait tout). groups : groupes à qui le sondage s'adresse, en JSON ; vide, tout le monde.
# frame : cadrage de l'image, « x y largeur hauteur » dans un bandeau de 3 sur 2 ; vide, elle est centrée.
# parts : pour combien ce participant compte dans cette dépense ; 0, comme indiqué dans sharers.
# lodging : aider les invités à se loger, près de lodging_town. lodging_list : adresses conseillées, une par ligne.
# lodging_join : aussi sur la page d'inscription, sans les adresses conseillées.
# lodging_gites : numéro de cette ville sur gites-de-france.com, repris du lien collé par l'organisateur.
# sharing : le partage des frais sert pour cette fête. host : ce participant est l'organisateur.
# pay_to, pay_pal, pay_url : comment rembourser cette personne, contact Wero, nom PayPal.Me et autre lien. Ceux de l'organisateur sont dans events :
# changer de foyer par erreur n'écrase ni ne garde rien chez un invité.
# Montants en centimes. Réponse : '' (pas encore), oui, non, peutetre. Mails : attente, encours, envoye, erreur.
# Canal d'un message : mail, sms (passerelle), ou whatsapp et telephone (envoyé à la main, noté par l'organisateur).
SETTINGS = {"public_url": "", "smtp_host": "", "smtp_port": 587, "smtp_security": "starttls", "smtp_user": "", "smtp_password": "",
            "from_name": "", "from_email": "",
            "phone_prefix": "33", "sms_mode": "", "sms_url": "", "sms_user": "", "sms_password": "", "sms_sim": 0,
            "sms_hour": 20, "sms_day": 50, "sms_people": 150, "sms_from": 9, "sms_to": 20,
            "free_alerts": False, "free_user": "", "free_key": ""}
SECRETS = {"smtp_password": "has_password", "sms_password": "has_sms_password", "free_key": "has_free_key"}


def new_token():
    return secrets.token_urlsafe(18)  # 144 bits : un lien ne se devine pas


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA secure_delete=ON")  # données personnelles : une suppression efface vraiment
        self.db.executescript(SCHEMA)
        for table, column, kind in ADDED:
            if column not in {c["name"] for c in self.rows(f"PRAGMA table_info({table})")}:
                self.run(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
                if column == "sharing":  # le partage déjà commencé reste en service
                    self.run("UPDATE events SET sharing=1 WHERE id IN (SELECT event_id FROM sharers)")
                if column == "silent":
                    self.run("UPDATE events SET silent=? WHERE NOT notify", " ".join(KINDS))
                if (table, column) == ("events", "pay_url"):
                    self.move_ways()
        self._one_ledger()
        # Un SMS en cours a un identifiant : son suivi reprend. Un mail coupé par un redémarrage a pu aboutir : il n'est pas refait tout seul.
        self.run("UPDATE mails SET status='erreur', message='Envoi interrompu, peut-être reçu' WHERE status='encours' AND channel='mail'")

    def move_ways(self, event_id=None):
        """Jusqu'à la 0.6.8, les moyens de paiement de l'organisateur étaient sur son foyer, et PayPal dans le lien de paiement."""
        for s in self.rows("SELECT * FROM sharers WHERE ? IS NULL OR event_id=?", event_id, event_id):
            ways = sharing.ways(s["pay_to"], s["pay_pal"], s["pay_url"])
            if s["host"]:
                self.update("events", s["event_id"], **ways)
            self.update("sharers", s["id"], **dict.fromkeys(ways, "") if s["host"] else ways)

    def _one_ledger(self):
        """Jusqu'à la 0.6.6, les paiements des prestations et les dépenses partagées étaient deux listes sans lien : elles n'en font plus qu'une."""
        if "line_id" in {c["name"] for c in self.rows("PRAGMA table_info(expenses)")}:
            return
        self.db.execute("PRAGMA foreign_keys=OFF")  # sans quoi remplacer la table effacerait qui partage quoi
        with self.tx():
            self.run(f"CREATE TABLE expenses_new {EXPENSES}")
            self.run("INSERT INTO expenses_new (id, event_id, kind, label, amount, day, payer_id) SELECT id, event_id, kind, label, amount, day, payer_id FROM expenses")
            self.run("DROP TABLE expenses")
            self.run("ALTER TABLE expenses_new RENAME TO expenses")
            for p in self.rows("SELECT p.*, l.event_id, l.label AS line FROM payments p JOIN lines l ON l.id=p.line_id ORDER BY p.id"):
                # Paiement déjà repris à la main dans une dépense : c'est la même somme, elle ne compte qu'une fois.
                same = p["paid"] and next((e for e in self.rows("SELECT * FROM expenses WHERE event_id=? AND kind='frais' AND line_id IS NULL AND amount=? AND day=?",
                                                                p["event_id"], p["amount"], p["paid"])
                                           if e["label"] in {f"{p['line']}{colon}{p['label']}"[:120].strip() for colon in (" : ", "\u00a0: ", ": ")}), None)
                if same:
                    self.update("expenses", same["id"], line_id=p["line_id"], label=p["label"], due=p["due"])
                else:
                    self.insert("expenses", event_id=p["event_id"], line_id=p["line_id"], label=p["label"], amount=p["amount"], due=p["due"], day=p["paid"], paid=int(bool(p["paid"])))
            self.run("DROP TABLE payments")
        self.db.execute("PRAGMA foreign_keys=ON")

    def close(self):
        with self.lock:
            self.db.close()

    def run(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args)

    @contextlib.contextmanager
    def tx(self):
        """Tout ou rien, sans qu'un autre fil d'exécution ne s'intercale."""
        with self.lock:
            self.db.execute("BEGIN")
            try:
                yield
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            self.db.execute("COMMIT")

    def rows(self, sql, *args):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args)]

    def one(self, sql, *args):
        return next(iter(self.rows(sql, *args)), None)

    def insert(self, table, **values):  # noms de table et de colonnes toujours fixés par le code
        cols = ", ".join(values)
        return self.run(f"INSERT INTO {table} ({cols}) VALUES ({', '.join('?' * len(values))})", *values.values()).lastrowid

    def update(self, table, row_id, **values):
        return self.run(f"UPDATE {table} SET {', '.join(f'{k}=?' for k in values)} WHERE id=?", *values.values(), row_id).rowcount

    def add_household(self, event_id, **values):
        return self.insert("households", event_id=event_id, token=new_token(), created=time.time(), **values)

    def get(self, key, default=None):
        row = self.one("SELECT value FROM settings WHERE key=?", key)
        return json.loads(row["value"]) if row else default

    def set(self, key, value):
        self.run("INSERT INTO settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, json.dumps(value))

    def settings(self):
        return SETTINGS | (self.get("settings") or {})
