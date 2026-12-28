"""Fil d'exécution commun aux envois : mails, SMS et alertes."""

from __future__ import annotations

import logging
import threading


class Worker:
    name = ""
    IDLE = 30  # secondes entre deux passages quand rien ne presse

    def __init__(self, store):
        self.store, self.wake, self.stopping = store, threading.Event(), threading.Event()
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self._loop, daemon=True, name=self.name)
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
                delay = self.turn()
            except Exception:
                logging.exception("Envois (%s)", self.name)
                delay = self.IDLE
            self.wake.wait(delay)

    def turn(self):
        """Un passage ; renvoie l'attente avant le suivant, en secondes."""
        raise NotImplementedError
