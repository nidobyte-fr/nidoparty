"""Page d'invitation : carte, régimes, question de l'organisateur et QR codes."""

import struct
import zlib

import pytest
import segno

from app import ctx, pages, qr

YES = {"answer": "oui", "adults": "2", "children": "0"}


def test_lien_vers_la_carte(guest, party, add):
    token = add()[1]
    assert "https://www.google.com/maps/search/?api=1&amp;query=1%20rue%20du%20Test%20Ville" in guest.get(f"/i/{token}").text
    ctx.store.update("events", party, place="")
    assert "google.com/maps" not in guest.get(f"/i/{token}").text


def test_pas_de_carte_avant_la_validation(guest, party, add):
    house, token = add()
    ctx.store.update("households", house, pending=1)
    page = guest.get(f"/i/{token}").text
    assert "google.com/maps" not in page and "rue du Test" not in page


def test_regimes_a_cocher(guest, add):
    house, token = add()
    assert '<details class="diets">' in guest.get(f"/i/{token}").text
    guest.post(f"/i/{token}", data=YES | {"regime": ["Sans gluten", "Végétarien", "<inconnu>"], "diet": "Sam : sésame, kiwi"})
    assert ctx.store.one("SELECT diet FROM households WHERE id=?", house)["diet"] == "Végétarien, Sans gluten, Sam : sésame, kiwi"
    page = guest.get(f"/i/{token}").text
    assert '<details class="diets" open>' in page
    assert page.count('name="regime"') == len(pages.DIETS) and 'value="Sans gluten" checked' in page and 'value="Halal" aria-label="Halal">' in page and 'value="Sam : sésame, kiwi"' in page
    guest.post(f"/i/{token}", data=YES)
    assert ctx.store.one("SELECT diet FROM households WHERE id=?", house)["diet"] == ""


def test_regimes_gardes_apres_une_erreur(guest, add):
    page = guest.post(f"/i/{add()[1]}", data={"answer": "", "regime": "Halal"}).text
    assert 'value="Halal" checked' in page


def test_texte_deja_note():
    assert pages.split_diets("sans gluten, noix") == ({"Sans gluten"}, "noix") and pages.split_diets("") == (set(), "")


@pytest.mark.parametrize("ask, signed, seen", [("", "", "Un mot pour l'organisateur"), ("", "Camille & Alex", "Un mot pour Camille &amp; Alex"), ("Une chanson <3 ?", "Camille", "Une chanson &lt;3 ?")])
def test_question_de_l_organisateur(guest, party, add, ask, signed, seen):
    ctx.store.update("events", party, ask=ask, host=signed)
    assert seen in guest.get(f"/i/{add()[1]}").text


def _modules(png):
    """Relit l'image : un point au centre de chaque carré."""
    size = struct.unpack(">I", png[16:20])[0]
    at = png.index(b"IDAT")
    raw = zlib.decompress(png[at + 4:at + 4 + struct.unpack(">I", png[at - 4:at])[0]])
    count = size // qr.SIDE
    return [[raw[(y * qr.SIDE + 6) * (size + 1) + 1 + x * qr.SIDE + 6] == 0 for x in range(count)] for y in range(count)]


def test_image_du_qr_code():
    link = "https://fete.exemple.fr/i/" + "a" * 24
    seen, matrix = _modules(qr.png(link)), segno.make(link, error="m", micro=False).matrix
    m = qr.MARGIN
    assert not any(any(row) for row in seen[:m] + seen[-m:]) and [row[m:-m] for row in seen[m:-m]] == [[bool(c) for c in row] for row in matrix]


def test_qr_codes(host, guest, party, add):
    token = add()[1]
    assert "qr.png" not in guest.get(f"/i/{token}").text and guest.get(f"/i/{token}/qr.png").status_code == 404
    assert host.get(f"/api/events/{party}/join.png").status_code == 404
    ctx.store.set("settings", {"public_url": "https://fete.exemple.fr"})
    host.post(f"/api/events/{party}/join", json={"open": True, "show_place": False})
    assert f"{token}/qr.png" in guest.get(f"/i/{token}").text
    for answer in (guest.get(f"/i/{token}/qr.png"), host.get(f"/api/events/{party}/join.png")):
        assert answer.headers["content-type"] == "image/png" and answer.content.startswith(b"\x89PNG")


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_le_nom_de_l_hote_remplace_l_organisateur(lang):
    """Sur toutes les pages, une fête signée ne parle jamais de « l'organisateur »."""
    from app import main, pages
    from app.store import Store
    store = Store(":memory:")
    store.insert("events", title="Fête", created=0, host="Alex & Lou", join_token="x", day="2099-01-01")
    signed = store.one("SELECT * FROM events")
    share = {"id": 1, "pay_to": "", "pay_pal": "", "pay_url": "", "lent": True, "owed": 0, "paid": 5, "coming": 7, "costs": [], "moves": [], "done": []}
    house = main.SAMPLE | {"phone": "", "email": ""}
    for event, there in ((signed, True), (signed | {"host": ""}, False)):
        for page in (pages.join(event, lang), pages.join(event, lang, closed=True), pages.invitation(event, house, closed=True, lang=lang), pages.invitation(event, house, share=share, lang=lang),
                     pages.invitation(event, house | {"pending": 1}, lang=lang)):
            named = "l'organisateur" in page or "the organiser" in page
            assert named != there and ("Alex &amp; Lou" in page) == there
