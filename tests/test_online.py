"""Version en ligne : la fête d'exemple, les témoins de connexion, le rangement et les limites, sans navigateur."""
import asyncio
import json
from datetime import date

import pytest

from app import ctx, main, public
from online import server

SITE = "https://demo.exemple.fr"


@pytest.fixture
def online(monkeypatch):
    monkeypatch.setattr(main, "_allowed", main._allowed)  # remis en place après le test
    for kept in (public._posts, public._joins, public._once):
        kept.clear()
    app = server.Online()
    asyncio.run(app.start(SITE, date.today()))
    yield app
    ctx.close_all()
    app.folder.cleanup()


def ask(app, side, method, url, body=None, form=None, **more):
    headers = {"x-nidoparty": "1", "content-type": "application/json" if form is None else "application/x-www-form-urlencoded"}
    return asyncio.run(app.handle(side, method, url, headers, form.encode() if form is not None else json.dumps(body).encode() if body else b"", **more))


def read(app, path):
    status, _, body = ask(app, "o", "GET", path)
    assert status == 200
    return json.loads(body)


def test_party_day():
    for today in (date(2027, 1, 1), date(2027, 4, 20), date(2027, 8, 1), date(2027, 12, 31)):
        day = server.party_day(today)
        assert day.weekday() == 5 and 5 <= day.month <= 9 and (day - today).days >= 45


def test_sample(online):
    event = read(online, "/api/events/1")
    assert len(event["households"]) == len(server.HOUSES) and len(event["requests"]) == 2
    assert event["polls"] and event["lines"] and event["sharing"]["settlements"] and event["event"]["picture"]
    for h in event["households"]:
        assert h["phone"].startswith("06 39 98"), "numéro non réservé à la fiction"
        assert not h["email"] or h["email"].endswith("@example.org")
        status, headers, page = ask(online, "g", "GET", h["link"].removeprefix(SITE))
        assert status == 200 and "Les 30 ans de Camille" in page.decode()
        assert not {"content-security-policy", "x-frame-options"} & {k for k, _ in headers}
    assert online.pages()[0]["join"] and len(online.pages()[0]["guests"]) == len(server.HOUSES) + 2


def test_own_party_survives(online):
    """Une fête créée ici revient après une fermeture, et son export se reprend dans une installation."""
    online.changed()
    assert online.changed() is None
    status, _, body = ask(online, "o", "POST", "/api/events", {"title": "Ma fête"})
    assert status == 200
    mine = json.loads(body)["id"]
    saved = online.changed()
    online.load(*saved, "https://autre.exemple.fr")
    assert read(online, f"/api/events/{mine}")["event"]["title"] == "Ma fête"
    assert read(online, "/api/state")["settings"]["public_url"] == "https://autre.exemple.fr"
    status, _, body = ask(online, "o", "GET", "/api/parties/export?settings=true")
    assert status == 200 and "autre.exemple.fr" not in body.decode()
    assert len(json.loads(ask(online, "o", "POST", "/api/parties/import", json.loads(body))[2])["parties"]) == 2


def test_guest_cookies(online):
    """Langue et inscription, retenues d'habitude par le navigateur."""
    join = f"/e/{online.pages()[0]['join']}"
    assert ask(online, "g", "GET", f"{join}?lang=en")[0] == 303
    assert 'lang="en"' in ask(online, "g", "GET", join)[2].decode()
    assert ask(online, "g", "POST", join, form="name=Zoé&answer=oui&adults=1&children=0")[0] == 303
    online.load(*online.changed(), SITE)
    assert "Already signed up" in ask(online, "g", "GET", join)[2].decode()


def test_nothing_sent(online):
    for path in ("/api/settings/test", "/api/settings/test-sms", "/api/settings/test-free", "/api/households/1/mail"):
        for lang, text in server.MUTE.items():
            status, _, body = ask(online, "o", "POST", path, {"to": "a@example.org"}, lang=lang)
            assert status == 400 and json.loads(body)["detail"] == text
