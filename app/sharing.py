"""Partage des frais : part de chacun, soldes et remboursements à faire. Tout est en centimes entiers."""

from __future__ import annotations

PAY_URL = r"^(https://[^\s/@]+(/\S*)?)?$"  # sans « @ » avant le chemin : l'adresse affichée est bien celle qui s'ouvre


def split(amount, parts):
    """Répartit un montant selon des parts {id: nombre}, au centime près : la somme retombe toujours sur le montant."""
    total = sum(parts.values())
    shares = {k: amount * n // total for k, n in parts.items()}
    left = amount - sum(shares.values())
    for k in sorted(parts, key=lambda k: (-(amount * parts[k] % total), k))[:left]:
        shares[k] += 1
    return shares


def settle(balances):
    """Remboursements qui ramènent chaque solde à zéro : le plus endetté paie le plus en avance."""
    left, out = dict(balances), []
    while True:
        debtor = min(left, key=lambda k: (left[k], k), default=None)
        creditor = max(left, key=lambda k: (left[k], -k), default=None)
        if debtor is None or left[debtor] >= 0 or left[creditor] <= 0:
            return out
        amount = min(-left[debtor], left[creditor])
        left[debtor] += amount
        left[creditor] -= amount
        out.append({"from": debtor, "to": creditor, "amount": amount})


def load(store, event_id):
    """Toutes les dépenses de la fête, et les comptes entre participants pour celles qui sont partagées et payées."""
    sharers = store.rows("SELECT s.*, COALESCE(h.name, s.name) AS name FROM sharers s LEFT JOIN households h ON h.id=s.household_id WHERE s.event_id=? ORDER BY s.id", event_id)
    expenses = store.rows("SELECT e.*, l.label AS line FROM expenses e LEFT JOIN lines l ON l.id=e.line_id WHERE e.event_id=? ORDER BY e.day='', e.day DESC, e.id DESC", event_id)
    links = store.rows("SELECT x.* FROM expense_for x JOIN expenses e ON e.id=x.expense_id WHERE e.event_id=?", event_id)
    parts = {s["id"]: s["parts"] for s in sharers}
    paid, owed, coming, balance = ({s["id"]: 0 for s in sharers} for _ in range(4))
    for e in expenses:
        e["parts"] = {x["sharer_id"]: x["parts"] or parts[x["sharer_id"]] for x in links if x["expense_id"] == e["id"]}
        e["for"] = list(e["parts"])
        e["shares"] = split(e["amount"], e["parts"]) if e["for"] else {}
        counts = bool(e["for"]) and bool(e["paid"]) and e["payer_id"] is not None
        for k, share in e["shares"].items():
            if counts:
                balance[k] -= share
            if e["kind"] == "frais":
                (owed if counts else coming)[k] += share
        if counts:
            balance[e["payer_id"]] += e["amount"]
            if e["kind"] == "frais":  # un remboursement change les soldes, pas ce que la fête a coûté
                paid[e["payer_id"]] += e["amount"]
    for s in sharers:
        s |= {"paid": paid[s["id"]], "owed": owed[s["id"]], "coming": coming[s["id"]], "balance": balance[s["id"]]}
    return {"sharers": sharers, "expenses": expenses, "settlements": settle(balance), "total": sum(paid.values())}


def for_household(shared, house_id):
    """Ce qu'un foyer voit : les dépenses qu'il partage ou a payées pour d'autres, sa part, et les remboursements qui le concernent."""
    me = next((s for s in shared["sharers"] if s["household_id"] == house_id), None)
    mine = [e for e in shared["expenses"] if me and e["for"] and me["id"] in (e["payer_id"], *e["for"])]
    if not mine:
        return None
    people = {s["id"]: s for s in shared["sharers"]}
    costs = [{"label": f"{e['line']} : {e['label']}" if e["line"] else e["label"], "amount": e["amount"], "paid": bool(e["paid"]), "share": e["shares"].get(me["id"], 0), "parts": e["parts"].get(me["id"], 0),
              "of": sum(e["parts"].values()), "payer": "" if e["payer_id"] in (None, me["id"]) else people[e["payer_id"]]["name"]}
             for e in mine if e["kind"] == "frais"]
    moves = []
    for m in shared["settlements"]:
        if me["id"] in (m["from"], m["to"]):
            out = m["from"] == me["id"]
            moves.append({"out": out, "amount": m["amount"], **{k: people[m["to" if out else "from"]][k] for k in ("id", "name", "pay_to", "pay_url")}})
    done = [{"out": e["payer_id"] == me["id"], "amount": e["amount"], "declared": bool(e["declared"]), "name": people[e["for"][0] if e["payer_id"] == me["id"] else e["payer_id"]]["name"]}
            for e in mine if e["kind"] == "remboursement"]
    return {"id": me["id"], "pay_to": me["pay_to"], "pay_url": me["pay_url"], "lent": me["paid"] > 0 or any(not m["out"] for m in moves), "owed": me["owed"], "paid": me["paid"], "costs": costs, "moves": moves, "done": done}
