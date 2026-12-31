import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.update(NIDOPARTY_PASSWORD="motdepasse-test", NIDOPARTY_DATA=tempfile.mkdtemp(), TZ="Europe/Paris")
time.tzset()
os.environ.pop("SUPERVISOR_TOKEN", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import checks, ctx, main, public  # noqa: E402

MAIL = {"public_url": "https://fete.exemple.fr/", "smtp_host": "smtp.exemple.fr", "smtp_port": 587, "smtp_security": "starttls", "smtp_user": "moi",
        "smtp_password": "secret-smtp", "from_name": "Camille", "from_email": "camille@exemple.fr"}


def checked(channel):
    """Comme après un essai réussi avec les réglages actuels."""
    checks.record(ctx.store, channel, ctx.store.settings())


@pytest.fixture
def base(tmp_path):
    ctx.open_all(tmp_path, worker=False)
    main._failures.clear()
    for kept in (public._posts, public._joins, public._once):
        kept.clear()
    yield ctx.store
    ctx.close_all()


@pytest.fixture
def anonymous(base):
    return TestClient(main.app, headers={"x-nidoparty": "1"})


@pytest.fixture
def host(anonymous):
    assert anonymous.post("/api/login", json={"password": "motdepasse-test"}).status_code == 200
    return anonymous


@pytest.fixture
def guest(base):
    return TestClient(public.app, follow_redirects=False)


@pytest.fixture
def party(host):
    body = {"title": "Les 40 ans de <Camille>", "day": "2099-08-28", "start": "18:30", "stop": "02:00", "place": "1 rue du Test\nVille", "message": "Venez !"}
    return host.post("/api/events", json=body).json()["id"]


@pytest.fixture
def add(host, party):
    def make(**more):
        house = host.post(f"/api/events/{party}/households", json={"name": "Famille Test", "adults": 2, "children": 1} | more).json()["id"]
        return house, ctx.store.one("SELECT token FROM households WHERE id=?", house)["token"]
    return make
