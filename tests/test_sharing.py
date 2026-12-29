import random

import pytest

from app import ctx, sharing


@pytest.fixture
def friends(host, party, add):
    house, token = add(name="Alex et Sam")
    ids = [host.post(f"/api/events/{party}/sharers", json=s).json()["id"] for s in (
        {"name": "Camille"}, {"name": "Alex et Sam", "household_id": house, "parts": 2}, {"name": "Dominique"})]
    return ids, token


def spend(host, party, payer, shared_by, amount, **more):
    return host.post(f"/api/events/{party}/expenses", json={"label": "Courses", "amount": amount, "payer_id": payer, "shared_by": shared_by} | more)


def test_calcul_au_centime():
    assert sharing.split(1000, {1: 1, 2: 1, 3: 1}) == {1: 334, 2: 333, 3: 333}
    assert sharing.split(10000, {1: 1, 2: 2}) == {1: 3333, 2: 6667}
    rng = random.Random(1)
    for _ in range(300):
        parts = {k: rng.randint(1, 9) for k in range(rng.randint(1, 12))}
        balances, amount = dict.fromkeys(parts, 0), rng.randint(1, 10**7)
        shares = sharing.split(amount, parts)
        assert sum(shares.values()) == amount and all(abs(v - amount * parts[k] / sum(parts.values())) < 1 for k, v in shares.items())
        balances[0] += amount
        balances = {k: v - shares[k] for k, v in balances.items()}
        moves = sharing.settle(balances)
        for m in moves:
            balances[m["from"]] += m["amount"]
            balances[m["to"]] -= m["amount"]
        assert not any(balances.values()) and len(moves) < max(len(parts), 1)


def test_partage_et_remboursement(host, party, friends):
    (camille, alex, dom), _ = friends
    assert spend(host, party, camille, [camille, alex, dom], 10000).status_code == 200
    spend(host, party, dom, [dom, camille], 3000)
    seen = host.get(f"/api/events/{party}").json()["sharing"]
    assert {s["name"]: (s["paid"], s["owed"], s["balance"]) for s in seen["sharers"]} == {
        "Camille": (10000, 4000, 6000), "Alex et Sam": (0, 5000, -5000), "Dominique": (3000, 4000, -1000)}
    assert seen["total"] == 13000 and seen["settlements"] == [{"from": alex, "to": camille, "amount": 5000}, {"from": dom, "to": camille, "amount": 1000}]
    spend(host, party, alex, [camille], 5000, kind="remboursement")
    seen = host.get(f"/api/events/{party}").json()["sharing"]
    assert seen["total"] == 13000 and seen["settlements"] == [{"from": dom, "to": camille, "amount": 1000}]


def test_ce_que_voit_l_invite(host, guest, party, friends, add):
    (camille, alex, dom), token = friends
    _, other = add(name="Hors partage")
    spend(host, party, camille, [camille, alex, dom], 10000, label="Cadeau surprise")
    assert "Partage des frais" not in guest.get(f"/i/{token}").text  # masqué par défaut
    event = host.get(f"/api/events/{party}").json()["event"]
    host.put(f"/api/events/{party}", json={k: event[k] for k in ("title", "day", "start", "stop")} | {"show_shares": True})
    idle = host.post(f"/api/events/{party}/sharers", json={"name": "Hors partage", "household_id": ctx.store.one("SELECT id FROM households WHERE token=?", other)["id"]})
    assert idle.status_code == 200  # participe, mais aucune dépense ne le concerne
    page = guest.get(f"/i/{token}").text
    assert "Vous devez <strong>50\u00a0€</strong> à Camille." in page and "Cadeau surprise" not in page and "Dominique" not in page
    assert "Partage des frais" not in guest.get(f"/i/{other}").text


def test_saisies_refusees(host, party, friends):
    (camille, alex, dom), _ = friends
    far = host.post("/api/events", json={"title": "Autre"}).json()["id"]
    stranger = host.post(f"/api/events/{far}/sharers", json={"name": "X"}).json()["id"]
    assert spend(host, party, stranger, [camille], 100).status_code == 400
    assert spend(host, party, camille, [stranger], 100).status_code == 400
    assert spend(host, party, camille, [], 100).status_code == 422 and spend(host, party, camille, [dom], 0).status_code == 422
    house = ctx.store.one("SELECT id FROM households")["id"]
    assert host.post(f"/api/events/{party}/sharers", json={"name": "Bis", "household_id": house}).status_code == 409
    assert host.post(f"/api/events/{far}/sharers", json={"name": "Bis", "household_id": house}).status_code == 404
    made = spend(host, party, camille, [alex], 100).json()["id"]
    assert host.delete(f"/api/sharers/{alex}").status_code == 409
    host.delete(f"/api/households/{house}")  # le foyer part, sa part des frais reste
    assert len(host.get(f"/api/events/{party}").json()["sharing"]["sharers"]) == 3
    host.delete(f"/api/expenses/{made}")
    assert host.delete(f"/api/sharers/{alex}").status_code == 200
