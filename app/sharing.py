"""Partage des frais : part de chacun, soldes et remboursements à faire. Tout est en centimes entiers."""

from __future__ import annotations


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
    sharers = store.rows("SELECT * FROM sharers WHERE event_id=? ORDER BY id", event_id)
    expenses = store.rows("SELECT * FROM expenses WHERE event_id=? ORDER BY day='', day DESC, id DESC", event_id)
    links = store.rows("SELECT x.* FROM expense_for x JOIN expenses e ON e.id=x.expense_id WHERE e.event_id=?", event_id)
    parts = {s["id"]: s["parts"] for s in sharers}
    paid, owed, balance = ({s["id"]: 0 for s in sharers} for _ in range(3))
    for e in expenses:
        e["for"] = [x["sharer_id"] for x in links if x["expense_id"] == e["id"]]
        balance[e["payer_id"]] += e["amount"]
        for k, share in split(e["amount"], {k: parts[k] for k in e["for"]}).items():
            balance[k] -= share
            if e["kind"] == "frais":
                owed[k] += share
        if e["kind"] == "frais":  # un remboursement change les soldes, pas ce que la fête a coûté
            paid[e["payer_id"]] += e["amount"]
    for s in sharers:
        s |= {"paid": paid[s["id"]], "owed": owed[s["id"]], "balance": balance[s["id"]]}
    return {"sharers": sharers, "expenses": expenses, "settlements": settle(balance), "total": sum(paid.values())}


def for_household(shared, house_id):
    """Ce qu'un foyer voit : sa part et les remboursements qui le concernent, rien des autres."""
    me = next((s for s in shared["sharers"] if s["household_id"] == house_id), None)
    if not me or not any(me["id"] in (e["payer_id"], *e["for"]) for e in shared["expenses"]):
        return None
    names = {s["id"]: s["name"] for s in shared["sharers"]}
    moves = [(m["from"] == me["id"], names[m["to"] if m["from"] == me["id"] else m["from"]], m["amount"])
             for m in shared["settlements"] if me["id"] in (m["from"], m["to"])]
    return {"owed": me["owed"], "paid": me["paid"], "moves": moves}
