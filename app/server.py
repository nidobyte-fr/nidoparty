"""Lance les deux serveurs : organisateur (8099, Ingress) et invités (8098, à exposer)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal

import uvicorn

from . import NAME, VERSION, ctx, main, public


class Server(uvicorn.Server):
    @contextlib.contextmanager
    def capture_signals(self):  # un seul gestionnaire pour les deux serveurs, dans run()
        yield


def _config(app, port, **more):
    # proxy_headers=False : l'adresse vue est celle de la connexion réelle, c'est elle qui prouve
    # que la requête vient du proxy Ingress. access_log=False : les liens personnels restent hors du journal.
    return uvicorn.Config(app, host="0.0.0.0", port=port, proxy_headers=False, server_header=False, access_log=False, log_config=None, lifespan="off",
                          timeout_graceful_shutdown=5, **more)


async def run():
    servers = [Server(_config(main.app, 8099)), Server(_config(public.app, 8098, limit_concurrency=200, timeout_keep_alive=5))]

    def stop():
        for s in servers:
            s.should_exit = True

    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop)

    async def serve(s):
        try:
            await s.serve()
        finally:
            stop()  # si l'un s'arrête, l'autre aussi : le conteneur est relancé en entier

    await asyncio.gather(*map(serve, servers))


if __name__ == "__main__":
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "info").upper(), format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("uvicorn").setLevel(logging.WARNING)
    ctx.open_all()
    if not main.ADDON and not main.PASSWORD:
        logging.warning("NIDOPARTY_PASSWORD n'est pas défini : l'accès organisateur est refusé.")
    logging.info("%s %s démarré : organisateur sur 8099, invités sur 8098", NAME, VERSION)
    try:
        asyncio.run(run())
    finally:
        ctx.close_all()
