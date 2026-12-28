"""Import et export de la liste des invités en CSV."""

from __future__ import annotations

import csv
import io
import re
import unicodedata

MAX_ROWS = 2000
EMAIL = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$")
COLUMNS = {
    "name": ("personne ou foyer", "foyer", "nom", "personne", "invite", "invites", "name"),
    "grp": ("groupe", "group", "categorie"),
    "adults": ("adultes", "adulte", "adults", "nombre", "nombre de personnes"),
    "children": ("enfants", "enfant", "children"),
    "invite": ("invitation",),
    "answer": ("reponse", "presence", "rsvp"),
    "contact": ("contact",),
    "email": ("mail", "e-mail", "email", "adresse mail", "adresse e-mail", "courriel"),
    "phone": ("telephone", "tel", "portable", "mobile", "phone"),
    "diet": ("regime, allergies", "regime", "regimes", "allergies", "regime alimentaire"),
    "notes": ("notes", "note", "commentaire", "remarques"),
}
HEADER = ["Personne ou foyer", "Groupe", "Adultes", "Enfants", "Invitation", "Réponse", "E-mail", "Téléphone", "Régime, allergies", "Notes",
          "Adultes présents", "Enfants présents", "Message de l'invité", "Lien personnel"]
ANSWERS = {"oui": "Oui", "non": "Non", "peutetre": "Peut-être", "": ""}


class ImportFailed(Exception):
    pass


def norm(text):
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", text).strip()


def decode(raw):
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1")


def _table(text):
    """Lignes du fichier, avec le séparateur qui fait apparaître une ligne d'en-tête."""
    for sep in (";", ",", "\t"):
        try:
            rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=sep))
        except csv.Error:
            continue
        for n, row in enumerate(rows[:20]):  # l'en-tête peut suivre un titre ou des totaux
            fields = {}
            for i, cell in enumerate(row):
                field = next((f for f, names in COLUMNS.items() if norm(cell) in names), None)
                if field and field not in fields:
                    fields[field] = i
            if "name" in fields and (len(fields) > 1 or sum(bool(c.strip()) for c in row) == 1 and sep not in text):
                return rows[n + 1:], fields, n + 2
    raise ImportFailed("Aucune ligne d'en-tête reconnue : il faut au moins une colonne « Personne ou foyer » ou « Nom », et une autre comme « Adultes »")


def _count(text, default):
    if not text:
        return default
    m = re.fullmatch(r"(\d{1,2})(?:[.,]0+)?", text)
    if not m or int(m[1]) > 50:
        raise ValueError(f"nombre incompris « {text[:20]} »")
    return int(m[1])


def parse(raw):
    """Renvoie (foyers, avertissements)."""
    rows, fields, first = _table(decode(raw))
    out, warnings = [], []
    if len(rows) > MAX_ROWS:
        raise ImportFailed(f"Fichier trop long : {MAX_ROWS} lignes au plus")
    for n, row in enumerate(rows, first):
        def cell(field, size=200):
            i = fields.get(field)
            value = row[i].strip() if i is not None and i < len(row) else ""
            return re.sub(r"^'(?=[=+@-])", "", value)[:size]  # apostrophe ajoutée par notre export
        name = cell("name", 120)
        if not name:
            if any(c.strip() for c in row):
                warnings.append(f"Ligne {n} ignorée : pas de nom")
            continue
        try:
            adults, children = _count(cell("adults"), 1), _count(cell("children"), 0)
        except ValueError as err:
            warnings.append(f"Ligne {n} ignorée ({name}) : {err}")
            continue
        email, phone = cell("email"), cell("phone", 40)
        contact = cell("contact")
        if found := re.search(r"[^\s,;<>()]+@[^\s,;<>()]+", contact):
            email = email or found[0]
            contact = contact.replace(found[0], "")
        phone = phone or contact.strip(" ,;/<>()\n")[:40]
        if email and not EMAIL.match(email):
            warnings.append(f"Ligne {n} ({name}) : adresse mail non valable, laissée vide")
            email = ""
        answer = {"oui": "oui", "yes": "oui", "non": "non", "no": "non", "peut-etre": "peutetre"}.get(norm(cell("answer")), "")
        out.append({"name": name, "grp": cell("grp", 60), "adults": adults, "children": children, "email": email, "phone": phone,
                    "invite": "avoir" if "voir" in norm(cell("invite")) else "oui", "answer": answer, "diet": cell("diet", 500), "notes": cell("notes", 1000)})
    return out, warnings


def _safe(value):
    """Un texte d'invité ne doit pas devenir une formule dans un tableur."""
    value = str(value)
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def export(households, link):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(HEADER)
    for h in households:
        came = h["answer"] in ("oui", "peutetre")
        writer.writerow([_safe(v) for v in (
            h["name"], h["grp"], h["adults"], h["children"], "À voir" if h["invite"] == "avoir" else "Sûr", ANSWERS[h["answer"]], h["email"], h["phone"],
            h["diet"], h["notes"], h["r_adults"] if came else "", h["r_children"] if came else "", h["comment"], link(h))])
    return "\ufeff" + out.getvalue()
