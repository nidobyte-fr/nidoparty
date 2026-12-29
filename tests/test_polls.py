import pytest

from app import ctx

DATES = {"question": "Quelle <date> ?", "kind": "date", "options": [{"label": "2099-09-04"}, {"label": "2099-08-28"}]}


@pytest.fixture
def poll(host, party):
    def make(**more):
        made = host.post(f"/api/events/{party}/polls", json=DATES | more)
        assert made.status_code == 200, made.text
        return made.json()["id"], [o["id"] for o in get(host, party, made.json()["id"])["options"]]
    return make


def get(host, party, poll_id):
    return next(p for p in host.get(f"/api/events/{party}").json()["polls"] if p["id"] == poll_id)


def vote(guest, token, poll_id, *choices):
    r = guest.post(f"/i/{token}/sondage/{poll_id}", data={"choix": [str(c) for c in choices]})
    assert r.status_code == 303, r.text
    return "?ok=" in r.headers["location"]


def test_vote_multiple(host, guest, add, party, poll):
    house, token = add()
    other, _ = add(name="Autre foyer")
    pid, (a, b) = poll()
    page = guest.get(f"/i/{token}").text
    assert "Quelle &lt;date&gt; ?" in page and page.index("Vendredi 28 août 2099") < page.index("Vendredi 4 septembre 2099") and "voix" not in page
    assert vote(guest, token, pid, a, b)
    seen = get(host, party, pid)
    assert [o["voters"] for o in seen["options"]] == [[house], [house]] and seen["voted"] == [house]
    assert vote(guest, token, pid, b)  # change d'avis
    assert [o["voters"] for o in get(host, party, pid)["options"]] == [[], [house]]
    assert vote(guest, token, pid, 0)
    seen = get(host, party, pid)
    assert [o["voters"] for o in seen["options"]] == [[], []] and seen["voted"] == [house]
    assert {h["id"]: h["to_vote"] for h in host.get(f"/api/events/{party}").json()["households"]} == {house: 0, other: 1}


def test_retour_apres_vote(guest, add, poll):
    _, token = add()
    pid, (a, _) = poll()
    r = guest.post(f"/i/{token}/sondage/{pid}", data={"choix": str(a)})
    assert r.headers["location"] == f"../../{token}?ok=s{pid}#sondage-{pid}"
    assert "vote est enregistré" in guest.get(f"/i/{token}?ok=s{pid}").text and "Vote non enregistré" in guest.get(f"/i/{token}?ko=s{pid}").text


def test_votes_refuses(host, guest, add, party, poll):
    _, token = add()
    pid, (a, b) = poll(multiple=False)
    _, (foreign, _) = poll(question="Autre")
    for bad in ((), (a, b), (foreign,), (0, a), ("x",), ("²",), (99999,)):
        assert not vote(guest, token, pid, *bad), bad
    assert get(host, party, pid)["voted"] == []
    assert not vote(guest, token, 999, a)
    assert guest.post(f"/i/{token}/sondage/x", data={"choix": "1"}).status_code == 404
    assert guest.post(f"/i/{'x' * 24}/sondage/{pid}", data={"choix": str(a)}).status_code == 404
    far = host.post("/api/events", json={"title": "Autre fête"}).json()["id"]
    alien = host.post(f"/api/events/{far}/polls", json=DATES).json()["id"]
    option = ctx.store.one("SELECT id FROM poll_options WHERE poll_id=?", alien)["id"]
    assert not vote(guest, token, alien, option)  # sondage d'une autre fête


def test_date_retenue(host, guest, add, party, poll):
    event = {"title": "Sans date"}
    host.put(f"/api/events/{party}", json=event)
    _, token = add()
    pid, (a, _) = poll()
    page = guest.get(f"/i/{token}").text
    assert "pas encore fixée" in page and 'name="answer"' not in page
    assert host.post(f"/api/polls/{pid}/close", json={"option_id": 9999}).status_code == 404
    assert host.post(f"/api/polls/{pid}/close", json={"option_id": a}).status_code == 200
    assert host.get(f"/api/events/{party}").json()["event"]["day"] == "2099-08-28"
    page = guest.get(f"/i/{token}").text
    assert 'name="answer"' in page and "sondage-" not in page and not vote(guest, token, pid, a)
    host.post(f"/api/polls/{pid}/reopen")
    assert vote(guest, token, pid, a)


def test_modifier_un_sondage(host, guest, add, party, poll):
    house, token = add()
    pid, (a, b) = poll(show_results=True)
    vote(guest, token, pid, a)
    assert "1 voix" in guest.get(f"/i/{token}").text
    keep = [{"id": a, "label": "2099-08-29"}, {"label": "2099-10-01"}]
    assert host.put(f"/api/polls/{pid}", json=DATES | {"options": keep, "multiple": False}).status_code == 400
    assert host.put(f"/api/polls/{pid}", json=DATES | {"options": keep}).status_code == 200
    options = get(host, party, pid)["options"]
    assert [(o["label"], o["voters"]) for o in options] == [("2099-08-29", [house]), ("2099-10-01", [])]
    assert host.delete(f"/api/polls/{pid}").status_code == 200
    assert ctx.store.one("SELECT COUNT(*) n FROM votes")["n"] == ctx.store.one("SELECT COUNT(*) n FROM ballots")["n"] == 0


@pytest.mark.parametrize("bad", [{"options": [{"label": "2099-08-28"}]}, {"options": [{"label": "2099-08-28"}] * 2}, {"options": [{"label": "28/08"}, {"label": "2099-08-28"}]},
                                 {"kind": "autre", "options": [{"label": "Été"}, {"label": "ete"}]}, {"question": " "}])
def test_sondages_refuses(host, party, bad):
    assert host.post(f"/api/events/{party}/polls", json=DATES | bad).status_code == 422


def test_sondage_pour_un_groupe(host, guest, party, poll, add):
    family, seen_by = add(grp="Famille")
    friend, other = add(name="Ami", grp="Amis")
    pid, (a, b) = poll(kind="autre", options=[{"label": "A"}, {"label": "B"}], groups=["famille"])
    assert "Quelle &lt;date&gt; ?" in guest.get(f"/i/{seen_by}").text and "Quelle &lt;date&gt; ?" not in guest.get(f"/i/{other}").text
    assert vote(guest, seen_by, pid, a) and not vote(guest, other, pid, b)
    found = get(host, party, pid)
    assert found["for"] == [family] and found["voted"] == [family] and found["groups"] == ["famille"]
    assert {h["name"]: h["to_vote"] for h in host.get(f"/api/events/{party}").json()["households"]} == {"Famille Test": 0, "Ami": 0}
    body = {"question": "Quoi ?", "options": found["options"], "multiple": True}
    assert host.put(f"/api/polls/{pid}", json=body | {"groups": ["Amis"]}).status_code == 200
    found = get(host, party, pid)  # le vote de la famille ne compte plus, sans être effacé
    assert found["for"] == [friend] and found["voted"] == [] and found["options"][0]["voters"] == []
    host.put(f"/api/polls/{pid}", json=body | {"groups": []})
    assert get(host, party, pid)["voted"] == [family] and "Quoi ?" in guest.get(f"/i/{other}").text


def test_sondage_de_date_d_un_autre_groupe(host, guest, party, poll, add):
    """Un foyer qui ne voit pas le sondage de date peut répondre tout de suite."""
    host.put(f"/api/events/{party}", json={"title": "Fête"})
    _, family = add(grp="Famille")
    _, friend = add(name="Ami", grp="Amis")
    poll(groups=["Famille"])
    assert 'name="answer"' not in guest.get(f"/i/{family}").text and 'name="answer"' in guest.get(f"/i/{friend}").text


def test_date_retenue_garde_la_duree(host, party, poll):
    host.put(f"/api/events/{party}", json={"title": "Fête", "day": "2099-08-01", "end_day": "2099-08-03"})
    pid, options = poll()
    host.post(f"/api/polls/{pid}/close", json={"option_id": options[0]})
    event = host.get(f"/api/events/{party}").json()["event"]
    assert (event["day"], event["end_day"]) == ("2099-08-28", "2099-08-30")
