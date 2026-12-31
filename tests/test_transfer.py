"""Export et import de fêtes entières."""

import json

import pytest

from app import ctx, transfer
from tests.conftest import MAIL
from tests.test_picture import jpeg


@pytest.fixture
def full(host, party, add):
    """Une fête qui se sert de tout."""
    (a, token), (b, _) = add(name="Alex", phone="06 00"), add(name="Lou", grp="Amis")
    host.post(f"/api/events/{party}/picture", content=jpeg())
    host.put(f"/api/events/{party}/picture/frame", json={"x": 0, "y": -1, "w": 3, "h": 4})
    host.post(f"/api/events/{party}/join", json={"open": True})
    line = host.post(f"/api/events/{party}/lines", json={"label": "Traiteur", "status": "reserve", "quotes": [{"provider": "X", "amount": 900, "chosen": True}]}).json()["id"]
    ids = [host.post(f"/api/events/{party}/sharers", json={"name": n, "household_id": h, "pay_url": "https://exemple.fr/x"}).json()["id"] for n, h in (("Alex", a), ("Lou", b), ("Seul", None))]
    host.post(f"/api/events/{party}/expenses", json={"label": "Acompte", "amount": 900, "line_id": line, "payer_id": ids[0], "shared_by": ids})
    host.post(f"/api/events/{party}/expenses", json={"label": "Solde", "amount": 100, "line_id": line, "paid": False})
    host.post(f"/api/events/{party}/expenses", json={"label": "Remboursement", "kind": "remboursement", "amount": 100, "payer_id": ids[1], "shared_by": [ids[0]]})
    poll = host.post(f"/api/events/{party}/polls", json={"question": "Où ?", "groups": ["Amis"], "options": [{"label": "Ici"}, {"label": "Là"}]}).json()["id"]
    options = [r["id"] for r in ctx.store.rows("SELECT id FROM poll_options ORDER BY id")]
    ctx.store.insert("ballots", poll_id=poll, household_id=b, voted=1)
    ctx.store.insert("votes", option_id=options[1], household_id=b)
    ctx.store.update("polls", poll, closed=1, winner=options[1])
    ctx.store.insert("aliases", token="ancien-lien-de-vingt-lettres", household_id=a)
    for status in ("envoye", "attente"):
        ctx.store.insert("mails", household_id=a, kind="invitation", status=status, created=1, updated=1)
    return token


def content(event_id):
    """Contenu d'une fête, sans les identifiants ni les liens, qui changent."""
    s = ctx.store
    ask = lambda sql: sorted(tuple(r.values()) for r in s.rows(sql, event_id))  # noqa: E731
    event = {k: v for k, v in s.one("SELECT * FROM events WHERE id=?", event_id).items() if k not in ("id", "join_token")}
    return [event, ask("SELECT name, grp, phone, adults, created FROM households WHERE event_id=?"),
            sorted(map(str, s.rows("SELECT e.label, e.amount, e.paid, p.name AS who, l.label AS line FROM expenses e LEFT JOIN sharers p ON p.id=e.payer_id LEFT JOIN lines l ON l.id=e.line_id WHERE e.event_id=?", event_id))),
            ask("SELECT e.label, p.name FROM expense_for f JOIN expenses e ON e.id=f.expense_id JOIN sharers p ON p.id=f.sharer_id WHERE e.event_id=?"),
            ask("SELECT q.provider, q.chosen, l.label FROM quotes q JOIN lines l ON l.id=q.line_id WHERE l.event_id=?"),
            ask("SELECT p.question, p.groups, p.closed, o.label FROM polls p JOIN poll_options o ON o.id=p.winner WHERE p.event_id=?"),
            ask("SELECT o.label, h.name FROM votes v JOIN poll_options o ON o.id=v.option_id JOIN households h ON h.id=v.household_id WHERE h.event_id=?"),
            ask("SELECT m.kind, m.status, h.name FROM mails m JOIN households h ON h.id=m.household_id WHERE m.status='envoye' AND h.event_id=?")]


def test_aller_retour(host, guest, party, full):
    host.put("/api/settings", json={"free_user": "123", "free_key": "cle-secrete"})
    out = host.get("/api/parties/export")
    assert "attachment" in out.headers["content-disposition"] and "cle-secrete" not in out.text
    before = content(party)
    assert host.post("/api/parties/import", content=out.content).json() == {"parties": [{"title": "Les 40 ans de <Camille>", "day": "2099-08-28", "households": 2, "known": True}], "settings": [], "retype": ["free"]}
    # À côté de l'original : une copie, avec d'autres liens
    copy = host.post("/api/parties/import?pick=0", content=out.content).json()["ids"][0]
    assert copy != party and content(copy) == content(party) == before
    links = [r["token"] for r in ctx.store.rows("SELECT token FROM households")]
    assert len(set(links)) == 4 and ctx.store.one("SELECT COUNT(DISTINCT join_token) n FROM events")["n"] == 2
    assert host.get(f"/api/events/{copy}").json()["money"] == host.get(f"/api/events/{party}").json()["money"]
    # Sur une installation vide : les liens déjà envoyés marchent toujours, et rien ne repart
    for event_id in (copy, party):
        host.delete(f"/api/events/{event_id}")
    again = host.post("/api/parties/import?pick=0", content=out.content).json()["ids"][0]
    assert content(again) == before and guest.get(f"/i/{full}").status_code == guest.get("/i/ancien-lien-de-vingt-lettres").status_code == guest.get(f"/i/{full}/photo.jpg").status_code == 200
    assert not ctx.store.rows("SELECT 1 FROM mails WHERE status='attente'") and ctx.store.rows("PRAGMA foreign_key_check") == []


def test_export_de_la_0_6_8(host, party, full):
    """Moyens de paiement encore sur le foyer de l'organisateur, et un seul réglage pour tous les envois."""
    data = json.loads(host.get("/api/parties/export").content)
    event, sharers = data["parties"][0]["event"], data["parties"][0]["sharers"]
    for name in ("silent", "pay_to", "pay_pal", "pay_url"):
        del event[name]
    event["notify"] = 0
    for s, change in zip(sharers, ({"host": 1, "pay_to": "06", "pay_url": "https://paypal.me/alex"}, {"pay_url": "https://www.paypal.com/paypalme/lou"}, {})):
        s.pop("pay_pal")
        s.update(change)
    new = host.post("/api/parties/import?pick=0", content=json.dumps(data)).json()["ids"][0]
    assert ctx.store.one("SELECT silent, pay_to, pay_pal, pay_url FROM events WHERE id=?", new) == {"silent": "inscription invitation rappel sondage", "pay_to": "06", "pay_pal": "alex", "pay_url": ""}
    assert [tuple(r.values()) for r in ctx.store.rows("SELECT pay_to, pay_pal, pay_url FROM sharers WHERE event_id=? ORDER BY id", new)] == [("", "", ""), ("", "lou", ""), ("", "", "https://exemple.fr/x")]


def test_au_choix(host, party):
    other = host.post("/api/events", json={"title": "Autre"}).json()["id"]
    titles = lambda r: [p["event"]["title"] for p in r.json()["parties"]]  # noqa: E731
    assert titles(host.get(f"/api/parties/export?ids={other}")) == ["Autre"]
    every = host.get("/api/parties/export")
    assert len(titles(every)) == 2 and host.get("/api/parties/export?ids=1;2").status_code == 422
    assert len(host.post("/api/parties/import?pick=1", content=every.content).json()["ids"]) == 1
    assert [r["title"] for r in ctx.store.rows("SELECT title FROM events ORDER BY id")] == ["Les 40 ans de <Camille>", "Autre", "Autre"]


@pytest.mark.parametrize("raw", [b"", b"[]", b"{}", b"\xff", b'{"format": "nidoparty", "edition": 1, "parties": []}', b'{"format": "nidoparty", "edition": 2, "parties": [{}]}', b'{"format": "nidoparty", "edition": 1, "parties": [{"event": {}}]}'])
def test_fichiers_refuses(host, raw):
    assert host.post("/api/parties/import", content=raw).status_code == 400


def test_contenu_refuse_sans_rien_ajouter(host, party, full):
    good, before = host.get("/api/parties/export").content, ctx.store.one("SELECT COUNT(*) n FROM events")["n"]

    def spoil(table, **change):
        data = json.loads(good)
        (data["parties"][0][table] if table == "event" else data["parties"][0][table][0]).update(change)
        fine = json.loads(good)["parties"][0]
        return host.post("/api/parties/import?pick=0,1", content=json.dumps(data | {"parties": [fine, data["parties"][0]]}))
    for table, change in (("event", {"theme": "x"}), ("event", {"day": "2099-02-30"}), ("event", {"frame": "1 2"}), ("event", {"end_day": "2000-01-01"}), ("event", {"pay_url": "javascript:x"}), ("event", {"silent": "x"}), ("households", {"adults": "2"}), ("households", {"answer": "x"}),
                          ("households", {"name": None}), ("sharers", {"pay_url": "javascript:x"}), ("expenses", {"payer_id": 999}), ("expense_for", {"sharer_id": 999}), ("mails", {"status": "attente"}),
                          ("polls", {"groups": "{"}), ("polls", {"winner": 999}), ("lines", {"amount": -1}), ("votes", {"option_id": 999})):
        answer = spoil(table, **change)
        assert answer.status_code == 400 and "rien n'a été importé" in answer.json()["detail"], (table, change)
    data = json.loads(good)
    data["parties"][0]["picture"] = "PHN2Zz4="
    assert host.post("/api/parties/import?pick=0", content=json.dumps(data)).status_code == 400
    assert ctx.store.one("SELECT COUNT(*) n FROM events")["n"] == before
    assert spoil("households", inconnu=1, token="court").status_code == 200  # colonne d'une autre version ignorée, lien refait


def test_toutes_les_tables_sont_prises(base):
    """Une table ajoutée plus tard doit entrer dans l'export, ou être écartée ici exprès."""
    kept = {t for t, _, _ in transfer.TABLES} | {"events", "pictures"}
    apart = {"settings", "sms_log", "alerts"}
    assert {r["name"] for r in base.rows("SELECT name FROM sqlite_master WHERE type='table'")} == kept | apart


def test_base_de_l_ancien_identifiant(tmp_path):
    ctx.open_all(tmp_path, worker=False)
    ctx.store.set("repere", "garde")
    ctx.close_all()
    (tmp_path / "nidoparty.db").rename(tmp_path / "nidofete.db")
    ctx.open_all(tmp_path, worker=False)
    assert ctx.store.get("repere") == "garde" and not (tmp_path / "nidofete.db").exists()
    ctx.close_all()


def test_reglages_repris_sans_les_mots_de_passe(host, party):
    host.put("/api/settings", json=MAIL | {"sms_hour": 12, "free_user": "123", "free_key": "cle-secrete"})
    out = host.get("/api/parties/export")
    assert "secret" not in out.text and json.loads(out.content)["retype"] == ["mail", "free"]
    assert "settings" not in json.loads(host.get("/api/parties/export?settings=false").content)
    seen = lambda: host.post("/api/parties/import", content=out.content).json()  # noqa: E731
    assert seen()["settings"] == []  # rien ne changerait
    ctx.store.set("settings", {})
    assert [(s["part"], s["empty"]) for s in seen()["settings"]] == [("address", True), ("mail", True), ("sms", True), ("free", True)]
    assert host.post("/api/parties/import?settings=address,mail", content=out.content).json() == {"ids": []}
    now = ctx.store.settings()
    assert now["public_url"] == "https://fete.exemple.fr" and now["smtp_host"] == "smtp.exemple.fr" and now["smtp_password"] == "" and now["sms_hour"] == 20


def test_reglage_deja_rempli(host, party):
    host.put("/api/settings", json=MAIL)
    out = host.get("/api/parties/export").content
    host.put("/api/settings", json=MAIL | {"public_url": "autre.exemple.fr", "smtp_host": "smtp.autre.fr"})
    first = host.post("/api/parties/import", content=out).json()["settings"][0]
    assert first == {"part": "address", "empty": False, "value": "https://fete.exemple.fr", "now": "https://autre.exemple.fr"}
    host.post("/api/parties/import?pick=0", content=out)
    assert ctx.store.settings()["public_url"] == "https://autre.exemple.fr"  # rien n'est remplacé sans le demander
    host.post("/api/parties/import?settings=mail", content=out)
    assert ctx.store.settings()["smtp_host"] == "smtp.exemple.fr" and ctx.store.settings()["smtp_password"] == ""  # il était pour l'autre serveur


@pytest.mark.parametrize("change", [{"public_url": "javascript:x"}, {"sms_from": 20, "sms_to": 9}, {"smtp_security": "none"}, {"smtp_port": "x"}])
def test_reglages_illisibles(host, party, change):
    host.put("/api/settings", json=MAIL)
    data = json.loads(host.get("/api/parties/export").content)
    data["settings"] |= change
    ctx.store.set("settings", {})
    assert host.post("/api/parties/import?pick=0&settings=address", content=json.dumps(data)).status_code == 400
    assert ctx.store.one("SELECT COUNT(*) n FROM events")["n"] == 1 and not ctx.store.settings()["public_url"]
