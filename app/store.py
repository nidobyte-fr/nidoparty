"""Base SQLite : fêtes, foyers, mails, budget et réglages."""

from __future__ import annotations

import json
import secrets
import sqlite3
import threading
import time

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
CREATE TABLE IF NOT EXISTS mails (
  id INTEGER PRIMARY KEY, household_id INTEGER NOT NULL REFERENCES households(id) ON DELETE CASCADE, kind TEXT NOT NULL, status TEXT NOT NULL,
  tries INTEGER NOT NULL DEFAULT 0, next_try REAL NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '', created REAL NOT NULL, updated REAL NOT NULL);
-- Un seul mail en route par foyer : un double clic n'envoie pas deux fois.
CREATE UNIQUE INDEX IF NOT EXISTS mails_pending ON mails(household_id) WHERE status IN ('attente','encours');
CREATE TABLE IF NOT EXISTS lines (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE, label TEXT NOT NULL, provider TEXT NOT NULL DEFAULT '',
  contact TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'idee', amount INTEGER NOT NULL DEFAULT 0, per_person INTEGER NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT '', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY, line_id INTEGER NOT NULL REFERENCES lines(id) ON DELETE CASCADE, label TEXT NOT NULL, amount INTEGER NOT NULL,
  due TEXT NOT NULL DEFAULT '', paid TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
# Montants en centimes. Réponse : '' (pas encore), oui, non, peutetre. Mails : attente, encours, envoye, erreur.
SETTINGS = {"public_url": "", "smtp_host": "", "smtp_port": 587, "smtp_security": "starttls", "smtp_user": "", "smtp_password": "",
            "from_name": "", "from_email": ""}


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
        # Un envoi coupé par un redémarrage a pu aboutir : il n'est pas refait tout seul.
        self.run("UPDATE mails SET status='erreur', message='Envoi interrompu, peut-être reçu' WHERE status='encours'")

    def close(self):
        with self.lock:
            self.db.close()

    def run(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args)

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
