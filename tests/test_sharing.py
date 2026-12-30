import random
import re
import sqlite3

import pytest

from app import ctx, sharing
from app.store import Store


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
    host.put(f"/api/events/{party}", json={k: event[k] for k in ("title", "day", "start", "stop")} | {"sharing": True, "show_shares": True})
    idle = host.post(f"/api/events/{party}/sharers", json={"name": "Hors partage", "household_id": ctx.store.one("SELECT id FROM households WHERE token=?", other)["id"]})
    assert idle.status_code == 200  # participe, mais aucune dépense ne le concerne
    page = guest.get(f"/i/{token}").text
    assert "À payer à Camille <strong>50\u00a0€</strong>" in page and "Cadeau surprise" in page and "Vous comptez pour 2 sur 4." in page and "Dominique" not in page
    assert "Voyez avec Camille comment payer" in page and "Avec Wero" not in page
    assert "Partage des frais" not in guest.get(f"/i/{other}").text


def test_saisies_refusees(host, party, friends):
    (camille, alex, dom), _ = friends
    far = host.post("/api/events", json={"title": "Autre"}).json()["id"]
    stranger = host.post(f"/api/events/{far}/sharers", json={"name": "X"}).json()["id"]
    assert spend(host, party, stranger, [camille], 100).status_code == 400
    assert spend(host, party, camille, [stranger], 100).status_code == 400
    assert spend(host, party, None, [camille], 100).status_code == 422 and spend(host, party, camille, [dom], 0).status_code == 422
    assert spend(host, party, camille, [camille], 100, kind="remboursement").status_code == 422 and spend(host, party, None, [dom], 100, kind="remboursement").status_code == 422
    house = ctx.store.one("SELECT id FROM households")["id"]
    assert host.post(f"/api/events/{party}/sharers", json={"name": "Bis", "household_id": house}).status_code == 409
    assert host.post(f"/api/events/{far}/sharers", json={"name": "Bis", "household_id": house}).status_code == 404
    made = spend(host, party, camille, [alex], 100).json()["id"]
    assert host.delete(f"/api/sharers/{alex}").status_code == 409
    host.delete(f"/api/households/{house}")  # le foyer part, sa part des frais reste
    assert len(host.get(f"/api/events/{party}").json()["sharing"]["sharers"]) == 3
    host.delete(f"/api/expenses/{made}")
    assert host.delete(f"/api/sharers/{alex}").status_code == 200


def reveal(host, party):
    event = host.get(f"/api/events/{party}").json()["event"]
    host.put(f"/api/events/{party}", json={k: event[k] for k in ("title", "day", "start", "stop")} | {"sharing": True, "show_shares": True})


def test_depense_a_payer(host, guest, party, friends):
    """À payer, une dépense partagée annonce une part mais ne crée aucune dette ; sans partage, elle ne regarde pas les invités."""
    (camille, alex, _), token = friends
    reveal(host, party)
    spend(host, party, None, [], 700, label="Secret")
    line = host.post(f"/api/events/{party}/lines", json={"label": "Barnum"}).json()["id"]
    made = spend(host, party, None, [camille, alex], 9000, label="Solde", line_id=line, paid=False).json()["id"]
    seen = host.get(f"/api/events/{party}").json()["sharing"]
    assert seen["settlements"] == [] and seen["total"] == 0 and [s["coming"] for s in seen["sharers"]] == [3000, 6000, 0] and seen["expenses"][0]["payer_id"] is None
    page = guest.get(f"/i/{token}").text
    assert "Barnum : Solde" in page and "pas encore payé" in page and "rien à payer" not in page and "Votre part sera de <strong>60\u00a0€</strong>" in page and "Vos comptes" not in page and "Secret" not in page
    host.put(f"/api/expenses/{made}", json={"label": "Solde", "line_id": line, "amount": 9000, "payer_id": camille, "shared_by": [camille, alex]})
    assert host.get(f"/api/events/{party}").json()["sharing"]["settlements"] == [{"from": alex, "to": camille, "amount": 6000}]


def test_argent_avance(host, guest, party, friends):
    """Quelqu'un avance l'argent d'une dépense encore à payer : les autres lui doivent leur part tout de suite."""
    (camille, alex, _), token = friends
    reveal(host, party)
    line = host.post(f"/api/events/{party}/lines", json={"label": "Traiteur"}).json()["id"]
    made = spend(host, party, camille, [camille, alex], 9000, label="Solde", line_id=line, paid=False).json()["id"]
    state = host.get(f"/api/events/{party}").json()
    assert state["sharing"]["settlements"] == [{"from": alex, "to": camille, "amount": 6000}] and not state["sharing"]["expenses"][0]["paid"]
    assert state["lines"][0]["paid"] == 0  # le prestataire, lui, n'est pas encore payé
    page = guest.get(f"/i/{token}").text
    assert "À payer à Camille <strong>60\u00a0€</strong>" in page and "avancé par Camille" in page and "Votre part sera de" not in page
    spend(host, party, None, [alex], 1500, label="Vin", paid=False)
    page = guest.get(f"/i/{token}").text
    assert "Votre part sera de <strong>15\u00a0€</strong>" in page and "Entièrement à votre charge." in page
    ctx.store.update("lines", line, status="annule")  # prestation annulée : plus rien à demander
    assert host.get(f"/api/events/{party}").json()["sharing"]["settlements"] == [] and "Traiteur" not in guest.get(f"/i/{token}").text
    host.put(f"/api/expenses/{made}", json={"label": "Solde", "amount": 9000, "paid": False, "payer_id": camille})  # sans partage, rien à avancer
    assert ctx.store.one("SELECT payer_id FROM expenses WHERE id=?", made)["payer_id"] is None


def test_reunir_l_argent_avant_de_payer(host, guest, party, friends):
    """Les parts versées avant le paiement ne sont pas redemandées après."""
    (camille, alex, dom), token = friends
    reveal(host, party)
    body = {"label": "Repas", "amount": 9000, "shared_by": [camille, alex], "payer_id": camille}
    made = spend(host, party, camille, [camille, alex], 9000, label="Repas", paid=False, gather=True).json()["id"]
    page = guest.get(f"/i/{token}").text
    assert "À payer à Camille <strong>60\u00a0€</strong>" in page and "Camille collecte les parts pour payer" in page
    assert guest.post(f"/i/{token}/paiement/{camille}", data={"montant": 6000}).status_code == 303
    owes = lambda: host.get(f"/api/events/{party}").json()["sharing"]["settlements"]  # noqa: E731
    assert owes() == [] and "rien à payer" in guest.get(f"/i/{token}").text
    assert host.put(f"/api/expenses/{made}", json=body | {"gather": True}).status_code == 200  # payée : la collecte est finie
    assert owes() == [] and ctx.store.one("SELECT gather, paid FROM expenses WHERE id=?", made) == {"gather": 0, "paid": 1}
    page = guest.get(f"/i/{token}").text
    assert "payé par Camille" in page and "rien à payer" in page and "Votre part sera de" not in page
    host.put(f"/api/expenses/{made}", json=body | {"payer_id": dom})  # finalement payée par quelqu'un d'autre
    assert owes() == [{"from": camille, "to": dom, "amount": 9000}]


def test_l_invite_annonce_son_paiement(host, guest, party, friends, add):
    (camille, alex, dom), token = friends
    spend(host, party, camille, [camille, alex, dom], 10000)
    pay = lambda to, amount, who=token: guest.post(f"/i/{who}/paiement/{to}", data={"montant": amount})  # noqa: E731
    assert pay(camille, 5000).status_code == 404  # partage non montré
    reveal(host, party)
    for url in ("javascript:alert(1)", "http://exemple.fr/x"):
        assert host.put(f"/api/sharers/{camille}", json={"name": "Camille", "pay_url": url}).status_code == 422
    assert host.put(f"/api/sharers/{camille}", json={"name": "Camille", "pay_to": "camille@exemple.fr", "pay_url": "https://exemple.fr/camille"}).status_code == 200
    page = guest.get(f"/i/{token}").text
    assert "Avec Wero" in page and "camille@exemple.fr" in page and 'href="https://exemple.fr/camille"' in page and f"{token}/paiement/{camille}" in page
    _, other = add(name="Hors partage")
    for wrong in (pay(camille, 4999), pay(dom, 5000), pay("x", "y"), pay(camille, 5000, other)):
        assert wrong.status_code == 303
    assert len(host.get(f"/api/events/{party}").json()["sharing"]["expenses"]) == 1
    assert pay(camille, 5000).headers["location"] == f"../../{token}#frais" and pay(camille, 5000).status_code == 303  # deux appuis, un seul paiement
    seen = host.get(f"/api/events/{party}").json()["sharing"]
    told = [e for e in seen["expenses"] if e["declared"]]
    assert len(told) == 1 and seen["settlements"] == [{"from": dom, "to": camille, "amount": 2500}]
    page = guest.get(f"/i/{token}").text
    assert "rien à payer" in page and "annoncé, à vérifier" in page and "camille@exemple.fr" not in page
    host.put(f"/api/expenses/{told[0]['id']}", json={k: told[0][k] for k in ("label", "kind", "amount", "day", "payer_id")} | {"shared_by": told[0]["for"]})
    assert "à vérifier" not in guest.get(f"/i/{token}").text


def test_reprise_des_anciens_paiements(tmp_path):
    """Base de la 0.6.6 : les paiements des prestations rejoignent les dépenses, sans compter deux fois ceux qui y avaient été recopiés."""
    path = tmp_path / "vieux.db"
    Store(path).close()
    db = sqlite3.connect(path)
    db.executescript("""DROP TABLE expenses;
        CREATE TABLE expenses (id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE, kind TEXT NOT NULL DEFAULT 'frais', label TEXT NOT NULL,
          amount INTEGER NOT NULL, day TEXT NOT NULL DEFAULT '', payer_id INTEGER NOT NULL REFERENCES sharers(id) ON DELETE CASCADE);
        CREATE TABLE payments (id INTEGER PRIMARY KEY, line_id INTEGER NOT NULL REFERENCES lines(id) ON DELETE CASCADE, label TEXT NOT NULL, amount INTEGER NOT NULL,
          due TEXT NOT NULL DEFAULT '', paid TEXT NOT NULL DEFAULT '');
        INSERT INTO events (id, title, created) VALUES (1, 'Fête', 0);
        INSERT INTO lines (id, event_id, label, created) VALUES (4, 1, 'Traiteur', 0);
        INSERT INTO sharers (id, event_id, name) VALUES (1, 1, 'A'), (2, 1, 'B');
        INSERT INTO expenses VALUES (1, 1, 'frais', 'Traiteur : Acompte', 3000, '2099-01-01', 1), (2, 1, 'frais', 'Courses', 500, '', 2);
        INSERT INTO expense_for (expense_id, sharer_id) VALUES (1, 1), (1, 2), (2, 1);
        INSERT INTO payments VALUES (1, 4, 'Acompte', 3000, '2098-12-01', '2099-01-01'), (2, 4, 'Solde', 7000, '2099-08-01', '');""")
    db.close()
    for _ in range(2):
        store = Store(path)
        seen = sharing.load(store, 1)
        assert sorted((e["label"], e["amount"], e["due"], e["day"], e["paid"], e["payer_id"], e["line_id"], tuple(e["for"])) for e in seen["expenses"]) == [
            ("Acompte", 3000, "2098-12-01", "2099-01-01", 1, 1, 4, (1, 2)), ("Courses", 500, "", "", 1, 2, None, (1,)), ("Solde", 7000, "2099-08-01", "", 0, None, 4, ())]
        assert store.rows("PRAGMA foreign_key_check") == [] and store.one("PRAGMA foreign_keys")["foreign_keys"] == 1
        assert not store.one("SELECT 1 FROM sqlite_master WHERE name='payments'") and re.search(r"REFERENCES expenses\(", store.one("SELECT sql FROM sqlite_master WHERE name='expense_for'")["sql"])
        store.close()


def test_l_invite_dit_comment_le_rembourser(host, guest, party, friends, add):
    (camille, alex, _), token = friends
    house, debtor = add(name="Lou")
    lou = host.post(f"/api/events/{party}/sharers", json={"name": "Lou", "household_id": house}).json()["id"]
    save = lambda who=token, **f: guest.post(f"/i/{who}/remboursement", data=f)  # noqa: E731
    spend(host, party, alex, [alex, lou], 3000)
    assert save(wero="06").status_code == 404  # partage non montré
    reveal(host, party)
    assert save(debtor, wero="06").status_code == 404 and "Comment vous rembourser" not in guest.get(f"/i/{debtor}").text  # n'a rien avancé
    assert "Comment vous rembourser" in guest.get(f"/i/{token}").text
    assert save(wero="06 00", lien="paypal.me/alex").headers["location"] == f"../{token}?ok=lien#frais"
    page = guest.get(f"/i/{debtor}").text
    assert "06 00" in page and 'href="https://paypal.me/alex/10EUR"' in page and "<small>paypal.me/alex</small>" in page
    for wrong in ("javascript://x", "http://exemple.fr/x", "https://paypal.me@pirate.fr/x", "https://a b", "https://" + "x" * 500):
        assert "ko=lien" in save(lien=wrong).headers["location"], wrong
    assert "Non enregistré" in guest.get(f"/i/{token}?ko=lien").text
    assert ctx.store.one("SELECT pay_to, pay_pal, pay_url FROM sharers WHERE id=?", alex) == {"pay_to": "06 00", "pay_pal": "alex", "pay_url": ""}
    assert "ko=lien" in save(paypal="alex@exemple.fr").headers["location"] and "ok=lien" in save(paypal="@alex_2", lien="https://exemple.fr/x").headers["location"]
    page = guest.get(f"/i/{debtor}").text
    assert "paypal.me/alex_2/10EUR" in page and 'href="https://exemple.fr/x"' in page


def test_partage_desactive(host, guest, party, friends):
    """Sans partage, plus rien chez l'invité, même s'il devait voir ses comptes ; ce qui est noté revient avec l'option."""
    (camille, alex, _), token = friends
    spend(host, party, camille, [camille, alex], 9000)
    reveal(host, party)
    assert "Partage des frais" in guest.get(f"/i/{token}").text
    ctx.store.update("events", party, sharing=0)
    assert "Partage des frais" not in guest.get(f"/i/{token}").text and guest.post(f"/i/{token}/paiement/{camille}", data={"montant": 6000}).status_code == 404
    reveal(host, party)
    assert "À payer à Camille" in guest.get(f"/i/{token}").text


def test_moyens_de_paiement_de_l_organisateur(host, guest, party, friends, add):
    (camille, alex, dom), token = friends
    spend(host, party, camille, [camille, alex], 9000)
    reveal(host, party)
    put = lambda **body: host.put(f"/api/events/{party}/payee", json=body)  # noqa: E731
    seen = lambda: {s["name"]: (s["host"], s["pay_to"]) for s in host.get(f"/api/events/{party}").json()["sharing"]["sharers"]}  # noqa: E731
    assert put(sharer_id=camille, pay_to="camille@exemple.fr").status_code == 200 and "camille@exemple.fr" in guest.get(f"/i/{token}").text
    house, _ = add(name="Les hôtes", adults=2)
    assert put(household_id=house, pay_to="hote@exemple.fr").status_code == 200  # rejoint le partage
    assert seen() == {"Camille": (0, ""), "Alex et Sam": (0, ""), "Dominique": (0, ""), "Les hôtes": (1, "hote@exemple.fr")}
    assert put(household_id=house, pay_to="autre@exemple.fr").status_code == 200 and len(seen()) == 4
    assert put().status_code == 200 and not any(h for h, _ in seen().values())
    far = host.post("/api/events", json={"title": "Autre"}).json()["id"]
    assert host.put(f"/api/events/{far}/payee", json={"sharer_id": dom}).status_code == 404 and host.put(f"/api/events/{far}/payee", json={"household_id": house}).status_code == 404
    assert put(sharer_id=camille, pay_url="javascript:alert(1)").status_code == 422


def test_se_tromper_de_foyer_ne_perd_rien(host, guest, party, friends):
    """Les moyens de paiement de l'organisateur ne remplacent jamais ceux qu'un invité a indiqués."""
    (camille, alex, _), token = friends
    spend(host, party, alex, [camille, alex], 3000)
    reveal(host, party)
    assert "ok=lien" in guest.post(f"/i/{token}/remboursement", data={"wero": "contact-alex"}).headers["location"]
    ways = lambda: {s["name"]: s["pay_to"] for s in host.get(f"/api/events/{party}").json()["sharing"]["sharers"]}  # noqa: E731
    put = lambda who: host.put(f"/api/events/{party}/payee", json={"sharer_id": who, "pay_to": "contact-hote", "pay_pal": "https://paypal.me/hote"})  # noqa: E731
    put(alex)  # par erreur
    assert ways()["Alex et Sam"] == "contact-hote" and "contact-alex" not in guest.get(f"/i/{token}").text
    put(camille)
    assert ways() == {"Camille": "contact-hote", "Alex et Sam": "contact-alex", "Dominique": ""}
    assert ctx.store.one("SELECT pay_pal FROM events WHERE id=?", party)["pay_pal"] == "hote"


def test_l_organisateur_sur_sa_page_d_invite(host, guest, party, friends):
    (_, alex, dom), token = friends
    spend(host, party, alex, [dom, alex], 3000)
    reveal(host, party)
    host.put(f"/api/events/{party}/payee", json={"sharer_id": alex, "pay_to": "ancien"})
    guest.post(f"/i/{token}/remboursement", data={"wero": "nouveau"})
    assert ctx.store.one("SELECT pay_to FROM events WHERE id=?", party)["pay_to"] == "nouveau" and 'value="nouveau"' in guest.get(f"/i/{token}").text


@pytest.mark.parametrize("given, name", [("", ""), ("camille", "camille"), ("@camille", "camille"), ("paypal.me/Camille", "Camille"), ("https://www.paypal.me/camille/25", "camille"),
                                         ("https://www.paypal.com/paypalme/camille", "camille"), ("https://paypal.com/fr/paypalme/camille", "camille"), ("camille@exemple.fr", None),
                                         ("https://exemple.fr/camille", None), ("paypal.me", None), ("https://paypal.me/", None), ("a b", None)])
def test_nom_paypal(given, name):
    assert sharing.paypal(given) == name


def test_base_de_la_0_6_8(tmp_path):
    path = str(tmp_path / "ancienne.db")
    old = Store(path)
    for title, notify in (("Muette", 0), ("Bavarde", 1)):
        old.insert("events", title=title, created=1.0, notify=notify)
    old.insert("sharers", event_id=1, name="Hôte", host=1, pay_to="06", pay_url="https://paypal.me/hote/")
    old.insert("sharers", event_id=1, name="Alex", pay_url="https://exemple.fr/a")
    for table, column in (("events", "silent"), ("events", "pay_to"), ("events", "pay_pal"), ("events", "pay_url"), ("sharers", "pay_pal")):
        old.run(f"ALTER TABLE {table} DROP COLUMN {column}")
    old.close()
    new = Store(path)
    assert [tuple(e.values()) for e in new.rows("SELECT silent, pay_to, pay_pal, pay_url FROM events ORDER BY id")] == [("inscription invitation rappel sondage", "06", "hote", ""), ("", "", "", "")]
    assert [tuple(s.values()) for s in new.rows("SELECT pay_to, pay_pal, pay_url FROM sharers ORDER BY id")] == [("", "", ""), ("", "", "https://exemple.fr/a")]
    new.close()


def test_partage_commence_reste_en_service(tmp_path):
    path = str(tmp_path / "ancienne.db")
    old = Store(path)
    for title in ("Avec", "Sans"):
        old.insert("events", title=title, created=1.0)
    old.insert("sharers", event_id=1, name="Camille")
    old.run("ALTER TABLE events DROP COLUMN sharing")
    old.close()
    new = Store(path)
    assert [e["sharing"] for e in new.rows("SELECT sharing FROM events ORDER BY id")] == [1, 0]
    new.close()


def test_foyers_choisis_dans_la_depense(host, party, add):
    """Les foyers cochés deviennent participants, chacun pour son nombre d'adultes ou celui indiqué pour cette dépense."""
    a, _ = add(name="Alex et Sam", adults=2)
    b, _ = add(name="Charlie", adults=1)
    body = {"label": "Barnum", "amount": 9000, "payer": {"household_id": b}, "shared": [{"household_id": a}, {"household_id": b}]}
    first = host.post(f"/api/events/{party}/expenses", json=body).json()["id"]
    host.post(f"/api/events/{party}/expenses", json=body | {"label": "Vin", "amount": 5000, "shared": [{"household_id": a, "parts": 4}, {"name": "Dominique", "parts": 1}]})
    host.post(f"/api/events/{party}/expenses", json=body | {"label": "Pain", "amount": 100, "payer": {"name": "Dominique"}, "shared": [{"name": "Dominique"}]})
    seen = host.get(f"/api/events/{party}").json()["sharing"]
    assert {s["name"]: (s["paid"], s["owed"]) for s in seen["sharers"]} == {"Alex et Sam": (0, 6000 + 4000), "Charlie": (14000, 3000), "Dominique": (100, 1000 + 100)}
    vin = next(e for e in seen["expenses"] if e["label"] == "Vin")
    host.put(f"/api/expenses/{vin['id']}", json={"label": "Vin", "amount": 5000, "payer_id": vin["payer_id"], "shared_by": vin["for"]})  # sans nouveaux nombres, ils restent
    assert next(e for e in host.get(f"/api/events/{party}").json()["sharing"]["expenses"] if e["label"] == "Vin")["parts"] == vin["parts"]
    far = host.post("/api/events", json={"title": "Autre"}).json()["id"]
    for wrong in ({"shared": [{"household_id": 999}]}, {"shared": [{}]}, {"payer": {}}, {"payer": None}):
        assert host.put(f"/api/expenses/{first}", json=body | wrong).status_code in (400, 404, 422)
    assert host.post(f"/api/events/{far}/expenses", json=body).status_code == 404 and not host.get(f"/api/events/{far}").json()["sharing"]["sharers"]
