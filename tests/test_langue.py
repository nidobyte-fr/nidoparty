"""Interface, pages et messages en français et en anglais."""

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import pytest

from app import ctx, pages, texts

APP = Path(__file__).resolve().parent.parent / "app"
ENGLISH = {"accept-language": "en-GB,en;q=0.9,fr;q=0.5"}


def test_tous_les_textes_de_l_organisateur_sont_traduits():
    known = set(json.loads(f'"{k}"') for k in re.findall(r'"((?:[^"\\]|\\.)*)": "', (APP / "web/texts.js").read_text()))
    used = set(re.findall(r'\bL\("((?:[^"\\]|\\.)*)"', (APP / "web/index.html").read_text()))
    assert len(used) > 180 and not used - known


def test_tous_les_messages_du_serveur_sont_traduits():
    script = (APP / "web/texts.js").read_text()
    code = "".join(p.read_text() for p in APP.glob("*.py") if p.name != "public.py")
    messages = set(re.findall(r'(?:HTTPException\(\d+, |MailError\(|ImportFailed\(|Refused\(|_trouble\()"([^"{]+)"', code))
    assert len(messages) > 20 and not [m for m in messages if f'"{m}": ' not in script]


def test_tous_les_textes_des_invites_sont_traduits():
    code = (APP / "pages.py").read_text() + (APP / "public.py").read_text()
    used = set(re.findall(r'tr\((?:lang|event\["lang"\]), "([^"]+)"', code))
    assert len(used) > 30 and not used - set(texts.EN)
    for french, english in texts.EN.items():
        assert set(re.findall(r"{\w+}", french)) == set(re.findall(r"{\w+}", english)), french


@pytest.mark.parametrize("header, lang", [("", "fr"), ("de", "fr"), ("en-US,en;q=0.9", "en"), ("de,fr;q=0.3,en;q=0.8", "en"), ("fr;q=x,en", "en")])
def test_langue_de_l_appareil(header, lang):
    assert texts.preferred(header, "fr") == lang


def test_page_de_l_invite(guest, add):
    _, token = add()
    assert '<html lang="fr">' in guest.get(f"/i/{token}").text
    page = guest.get(f"/i/{token}", headers=ENGLISH).text
    assert '<html lang="en">' in page and "Will you be there?" in page and "Friday 28 August 2099 from 18:30 to 02:00" in page
    assert not re.search(r"Votre|réponse|Merci|Adultes", page)
    assert "Choose a reply" in guest.post(f"/i/{token}", data={"answer": ""}, headers=ENGLISH).text
    assert "Page not found" in guest.get("/i/inconnu", headers=ENGLISH).text


def test_choix_de_langue_retenu(guest, add):
    _, token = add()
    moved = guest.get(f"/i/{token}?lang=en")
    assert (moved.status_code, moved.headers["location"]) == (303, token)
    assert "Will you be there?" in guest.get(f"/i/{token}").text
    guest.get(f"/i/{token}?lang=fr", headers=ENGLISH)
    assert "Serez-vous là ?" in guest.get(f"/i/{token}", headers=ENGLISH).text
    assert guest.get(f"/i/{token}?lang=xx").status_code == 200


def test_messages_dans_la_langue_de_la_fete(host, guest, party, add):
    _, token = add()
    event = ctx.store.one("SELECT * FROM events WHERE id=?", party)
    assert event["lang"] == "fr"
    body = {k: event[k] for k in ("title", "day", "start", "stop", "place")} | {"lang": "en", "deadline": "2099-08-01"}
    assert host.put(f"/api/events/{party}", json=body).status_code == 200
    event, house = ctx.store.one("SELECT * FROM events WHERE id=?", party), ctx.store.one("SELECT * FROM households WHERE token=?", token)
    for kind in ("invitation", "rappel", "sondage"):
        whole = " ".join(pages.mail(event, house, kind, "https://x/", ["Which?"])) + pages.short(event, house, kind, "https://x/")
        assert "Hello Famille Test," in whole and not re.search(r"Bonjour|votre|avis|août|personnel,", whole), kind
    assert "by Saturday 1 August 2099" in pages.mail(event, house, "rappel", "x")[1]
    assert '<html lang="en">' in guest.get(f"/i/{token}").text  # sans préférence de l'appareil
    assert '<html lang="fr">' in guest.get(f"/i/{token}", headers={"accept-language": "fr"}).text
    assert host.get(f"/api/events/{party}").json()["event"]["when_en"].startswith("Friday 28 August")


def test_liste_en_anglais(host, party, add):
    add(answer="peutetre", invite="avoir")
    raw = host.get(f"/api/events/{party}/export.csv?lang=en").text
    assert "Name;Group;Adults" in raw and "Not sure;Maybe" in raw
    from app import guests
    (house,), _ = guests.parse(raw.encode())
    assert (house["answer"], house["invite"], house["adults"]) == ("peutetre", "avoir", 2)


def test_langue_en_haut_et_credits_en_bas(guest, add):
    page = guest.get(f"/i/{add()[1]}", headers=ENGLISH).text
    assert '<main><div class="tools"><a href=' in page and page.count('class="tools"') == 1
    credits = page.split('<footer class="credits">')[1]
    assert "Page made with" in credits and "© <a" in credits and ">MIT</a>" in credits and credits.count("noreferrer") == 3
    assert '<footer class="credits">' in guest.get("/i/inconnu").text


def test_jour_ou_nuit_au_choix(guest, add):
    _, token = add()
    device = "@media (prefers-color-scheme:dark)"
    assert device in guest.get("/style.css").text
    for mode, rule in (("nuit", "@media all"), ("jour", "@media not all")):
        sent = guest.get(f"/i/{token}?mode={mode}", follow_redirects=False)
        assert sent.status_code == 303 and sent.headers["location"] == token
        css = guest.get("/style.css")
        assert f"{rule} {{" in css.text and device not in css.text and css.headers["cache-control"] == "no-store"
    assert guest.get(f"/i/{token}?mode=autre", follow_redirects=False).status_code == 200


def test_icones(guest, add):
    _, token = add()
    for path in (f"/i/{token}", "/i/inconnu", "/a/b/c/d"):
        links = re.findall(r'<link rel="(?:icon|apple-touch-icon)" href="([^"]+)"', guest.get(path).text)
        assert len(links) == 3
        for link in links:
            icon = guest.get(urljoin(f"http://testserver{path}", link))
            assert icon.status_code == 200 and icon.headers["content-type"].startswith("image/") and "max-age" in icon.headers["cache-control"]
    assert guest.get("/index.html").status_code == guest.get("/texts.js").status_code == guest.get("/icon-512.png").status_code == 404
    css = (APP / "web/style.css").read_text()
    assert all(f"--deep:{color}" in css for color in pages.DEEP.values())
