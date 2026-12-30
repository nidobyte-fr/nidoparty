"""Où dormir : liens de recherche et adresses conseillées sur la page de l'invité."""

from datetime import date
from html import unescape
from re import findall
from urllib.parse import parse_qs, urlsplit

import pytest

from app import ctx, lodging


@pytest.fixture
def stay(party):
    ctx.store.update("events", party, lodging=1, lodging_town="35000 Rennes", day="2099-08-28", end_day="")
    return party


def _links(page):
    part = unescape(page.split('id="dormir"')[1].split("</section>")[0])
    return {url.hostname: url for url in map(urlsplit, findall(r'href="([^"]+)"', part))}


def test_absent_par_defaut(guest, add):
    assert 'id="dormir"' not in guest.get(f"/i/{add()[1]}").text


def test_liens_preremplis(guest, stay, add):
    house, token = add()
    ctx.store.update("households", house, answer="oui", r_adults=2, r_children=1)
    links = _links(guest.get(f"/i/{token}").text)
    booking, airbnb = parse_qs(links["www.booking.com"].query), parse_qs(links["www.airbnb.fr"].query)
    assert booking == {"ss": ["35000 Rennes"], "checkin": ["2099-08-28"], "checkout": ["2099-08-29"], "group_adults": ["2"], "group_children": ["1"], "no_rooms": ["1"]}
    assert links["www.airbnb.fr"].path == "/s/35000%20Rennes/homes" and airbnb == {"checkin": ["2099-08-28"], "checkout": ["2099-08-29"], "adults": ["2"], "children": ["1"]}
    page = unescape(guest.get(f"/i/{token}").text)
    assert all(f"query={what}+35000+Rennes" in page for what in ("H%C3%B4tels", "G%C3%AEtes", "Chambres+d%27h%C3%B4tes", "Campings")) and "<small>sur Booking</small>" in page
    assert not any("rue" in url.geturl() for url in links.values())  # la ville, jamais l'adresse


def test_dates_de_la_fete(guest, stay, add):
    token = add()[1]
    ctx.store.update("events", stay, end_day="2099-08-30")
    assert parse_qs(_links(guest.get(f"/i/{token}").text)["www.booking.com"].query)["checkout"] == ["2099-08-30"]
    ctx.store.update("events", stay, day="", end_day="")
    assert "checkin" not in _links(guest.get(f"/i/{token}").text)["www.booking.com"].query


def test_pas_montre_a_qui_ne_vient_pas_ni_apres(guest, stay, add):
    house, token = add()
    ctx.store.update("households", house, answer="non")
    assert 'id="dormir"' not in guest.get(f"/i/{token}").text
    event = ctx.store.one("SELECT * FROM events WHERE id=?", stay) | {"day": "2020-01-01"}
    assert date.today() > date(2020, 1, 2) and lodging.section(event, {"answer": "", "adults": 1, "children": 0}, "fr", "x") == ""


def test_ville_cachee_avant_la_validation(guest, stay, add):
    house, token = add()
    ctx.store.update("households", house, pending=1)
    assert "Rennes" not in guest.get(f"/i/{token}").text


def test_page_d_inscription(host, guest, stay, add):
    """Sur demande : les recherches autour de la ville, sans l'adresse ni les adresses conseillées."""
    host.post(f"/api/events/{stay}/join", json={"open": True})
    link = f"/e/{ctx.store.one('SELECT join_token FROM events WHERE id=?', stay)['join_token']}"
    ctx.store.update("events", stay, lodging_list="Hôtel du Parc")
    assert "Rennes" not in guest.get(link).text
    ctx.store.update("events", stay, lodging_join=1)
    page = guest.get(link).text
    assert 'id="dormir"' in page and "checkin=2099-08-28" in page and "Hôtel du Parc" not in page and "1 rue du Test" not in page
    add()
    house = ctx.store.one("SELECT * FROM households WHERE event_id=?", stay)
    own = f"/i/{house['token']}"
    ctx.store.update("households", house["id"], pending=1)
    assert 'id="dormir"' in guest.get(own).text and "Hôtel du Parc" not in guest.get(own).text
    ctx.store.update("households", house["id"], pending=0)
    assert "Hôtel du Parc" in guest.get(own).text


def test_adresses_conseillees(guest, stay, add):
    ctx.store.update("events", stay, lodging_town="", lodging_list="Hôtel <b>, https://www.exemple.fr/a?b=1&c=2.\n\nChez Jo javascript:alert(1)")
    page = guest.get(f"/i/{add()[1]}").text
    assert 'Hôtel &lt;b&gt;, <a href="https://www.exemple.fr/a?b=1&amp;c=2" target="_blank" rel="noopener noreferrer">exemple.fr</a>.' in page
    assert "<li>Chez Jo javascript:alert(1)</li>" in page and "booking.com" not in page


def test_gites_de_france(guest, stay, add):
    ctx.store.update("events", stay, lodging_gites="49436")
    house, token = add()
    ctx.store.update("households", house, answer="oui", r_adults=2, r_children=1)
    page = unescape(guest.get(f"/i/{token}").text)
    for kind in ("36172", "36174"):
        assert f"https://www.gites-de-france.com/fr/search?towns=49436&f%5B0%5D=type%3A{kind}&arrival=2099-08-28&departure=2099-08-29&adults=2&children=1" in page
    assert "query=G%C3%AEtes" not in page and "query=Campings" in page


@pytest.mark.parametrize("given, number", [("", ""), ("49436", "49436"), ("https://www.gites-de-france.com/fr/search?towns=49436&f%5B0%5D=type%3A36172", "49436"),
                                           ("https://www.gites-de-france.com/fr/search?f%5B0%5D=type%3A36172&towns=49436", "49436"), ("https://www.gites-de-france.com/fr/search?towns=49436", "49436"),
                                           ("https://www.gites-de-france.com/fr/towns?dep=35&type=36172", None), ("https://exemple.fr/fr/search?towns=1", None), ("Rennes", None)])
def test_numero_de_commune(host, party, given, number):
    assert lodging.gites(given) == number
    assert host.put(f"/api/events/{party}", json={"title": "Fête", "lodging_gites": given}).status_code == (422 if number is None else 200)


def test_reglage(host, party):
    event = {"title": "Fête", "lodging": True, "lodging_town": " 35000 Rennes ", "lodging_list": "Hôtel"}
    assert host.put(f"/api/events/{party}", json=event).status_code == 200
    saved = ctx.store.one("SELECT lodging, lodging_town, lodging_list FROM events WHERE id=?", party)
    assert saved == {"lodging": 1, "lodging_town": "35000 Rennes", "lodging_list": "Hôtel"}
