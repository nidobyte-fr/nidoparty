"""Contenu vu par les invités : page d'invitation, mails et fichier d'agenda."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from html import escape
from urllib.parse import quote, urlsplit

from . import lodging
from .texts import tr

DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
DAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
THEMES = {"nuit": "#3b3b98", "jardin": "#1f6b45", "corail": "#b0402b", "prune": "#7a2e6b"}
ANSWERS = {"oui": "Oui, avec plaisir", "peutetre": "Peut-être", "non": "Non, pas cette fois"}
# Texte enregistré : libellé court affiché sous le titre du groupe.
DIET_GROUPS = {
    "Je mange": {d: d for d in ("Végétarien", "Végan", "Halal", "Casher")},
    "Sans": {"Sans porc": "Porc", "Sans gluten": "Gluten", "Sans lactose": "Lactose", "Sans arachide": "Arachide",
             "Sans fruits à coque": "Fruits à coque", "Sans fruits de mer": "Fruits de mer"},
}
DIETS = [d for group in DIET_GROUPS.values() for d in group]
NO_DATE = "La date n'est pas encore fixée. Donnez votre avis dans le sondage, vous répondrez ensuite."


def long_day(iso, lang="fr"):
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    if lang == "en":
        return f"{DAYS_EN[d.weekday()]} {d.day} {MONTHS_EN[d.month - 1]} {d.year}"
    return f"{DAYS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MONTHS[d.month - 1]} {d.year}"


def _clock(time_, lang):
    return time_ if lang == "en" else re.sub(r"h00$", "h", time_.replace(":", "h").removeprefix("0"))


def hours(event, lang="fr"):
    clock = lambda t: _clock(t, lang)  # noqa: E731
    if not event["start"]:
        return tr(lang, "jusqu'à {stop}", stop=clock(event["stop"])) if event["stop"] else ""
    if event["stop"]:
        return tr(lang, "de {start} à {stop}", start=clock(event["start"]), stop=clock(event["stop"]))
    return tr(lang, "à partir de {start}", start=clock(event["start"]))


def when(event, lang="fr"):
    """Date et heures, toutes facultatives : « vendredi 28 août 2099 à partir de 18h », « du vendredi ... à 18h au dimanche ... »."""
    if event["day"] and event["end_day"]:
        at = lambda day, time_: long_day(day, lang) + (tr(lang, " à {time}", time=_clock(time_, lang)) if time_ else "")  # noqa: E731
        return tr(lang, "du {start} au {stop}", start=at(event["day"], event["start"]), stop=at(event["end_day"], event["stop"]))
    return " ".join(p for p in (long_day(event["day"], lang), hours(event, lang)) if p)


def _lines(text):
    return "<br>".join(escape(text).splitlines())


# Fond de l'en-tête de chaque thème, comme --deep dans style.css : le téléphone en colore sa barre du haut.
DEEP = {"nuit": "#25255f", "jardin": "#11452b", "corail": "#7c2616", "prune": "#4f1944"}


def _credits(lang):
    """Sans numéro de version : la page est publique. noreferrer : l'adresse de la page, personnelle, n'est pas transmise."""
    link = lambda url, text: f'<a href="{url}" target="_blank" rel="noopener noreferrer">{text}</a>'  # noqa: E731
    app = link("https://github.com/nidobyte-fr/hassio-addons", "NidoParty")
    return f"""<footer class="credits">{tr(lang, "Page créée avec {app}", app=app)} · © {link("https://nidobyte.fr", "Nidobyte")} · {link("https://github.com/nidobyte-fr/hassio-addons/blob/main/LICENSE", "MIT")}</footer>"""


def _document(title, theme, css, body, extra="", lang="fr", photo="", frame="", switch=""):
    """photo : adresse de l'image de la fête, en bandeau derrière le titre. frame : son cadrage, en attributs SVG car la page interdit les styles en ligne. switch : langue et jour ou nuit, tout en haut, par-dessus l'image."""
    image = f'<img class="bandeau" src="{escape(photo)}" alt="">' if photo else ""
    if photo and frame:
        x, y, w, h = map(float, frame.split())
        image = f'<svg class="bandeau" viewBox="0 0 3 2" aria-hidden="true"><image href="{escape(photo)}" x="{x}" y="{y}" width="{w}" height="{h}" preserveAspectRatio="xMidYMid slice"/></svg>'
    root = css.removesuffix("style.css")
    return f"""<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>{escape(title)}</title>{extra}
<meta name="theme-color" content="{DEEP.get(theme, DEEP["nuit"])}"><link rel="icon" href="{root}icon.svg" type="image/svg+xml"><link rel="icon" href="{root}icon-192.png" sizes="192x192" type="image/png"><link rel="apple-touch-icon" href="{root}icon-180.png">
<link rel="stylesheet" href="{css}"></head><body class="{escape(theme)}"><main>{switch}{image}{body}{_credits(lang)}</main></body></html>"""


def notice(title, text, css="../style.css", lang="fr"):
    title, text = tr(lang, title), tr(lang, text)
    return _document(title, "nuit", css, f'<header><h1>{escape(title)}</h1></header><section><p>{escape(text)}</p></section>', lang=lang)


def _counter(name, label, value):
    """Liste de 0 à 20 ; un nombre plus grand, déjà noté par l'organisateur, y est ajouté."""
    numbers = [str(n) for n in range(21)]
    if re.fullmatch(r"[1-9]\d", str(value), re.A) and str(value) not in numbers:
        numbers.append(str(value))
    options = "".join(f'<option{" selected" if n == str(value) else ""}>{n}</option>' for n in numbers)
    return f'<label for="{name}">{label}<select id="{name}" name="{name}">{options}</select></label>'


def option_label(poll, label, lang="fr"):
    day = long_day(label, lang) if poll["kind"] == "date" else ""
    return day[:1].upper() + day[1:] if poll["kind"] == "date" else label


def _poll(poll, house, lang, state=""):
    mine, voted = {o["id"] for o in poll["options"] if house["id"] in o["voters"]}, house["id"] in poll["voted"]
    kind = "checkbox" if poll["multiple"] else "radio"

    def votes(n):
        return tr(lang, "1 voix") if n == 1 else f"{n} {tr(lang, 'voix')}"

    def choice(value, label, checked, count=""):
        return (f'<label class="choice"><input type="{kind}" name="choix" value="{value}"{" required" if kind == "radio" else ""}{" checked" if checked else ""}>'
                f'<span>{escape(label)}</span>{count}</label>')
    rows = "".join(choice(o["id"], option_label(poll, o["label"], lang), o["id"] in mine,
                          f'<small>{votes(len(o["voters"]))}</small>' if poll["show_results"] else "") for o in poll["options"])
    rows += choice(0, tr(lang, "Aucun ne me convient"), voted and not mine)
    status = {"ok": f'<p class="ok" role="status">{tr(lang, "Merci, votre vote est enregistré. Vous pouvez le modifier ici.")}</p>' if voted else "",
              "ko": f'<p class="error" role="alert">{tr(lang, "Vote non enregistré : cochez au moins un choix, ou seulement « Aucun ne me convient ».")}</p>'}.get(state, "")
    return f"""<section id="sondage-{poll["id"]}"><h2>{escape(poll["question"])}</h2>{status}
<form method="post" action="{escape(house["token"])}/sondage/{poll["id"]}"><fieldset><legend>{tr(lang, "Cochez tout ce qui vous convient" if poll["multiple"] else "Un seul choix")}</legend>{rows}</fieldset>
<button class="button">{tr(lang, "Modifier mon vote" if voted else "Voter")}</button></form></section>"""


def _host(event, lang):
    """Qui invite : la signature de la fête. Les phrases évitent « que », « de » et l'accord du verbe : le nom peut commencer par une voyelle ou en réunir deux."""
    return escape(event["host"]) or tr(lang, "l'organisateur")


def euros(cents, lang="fr"):
    if lang == "en":
        return f"€{cents // 100:,}" + (f".{cents % 100:02d}" if cents % 100 else "")
    whole = f"{cents // 100:,}".replace(",", "\u202f")
    return whole + (f",{cents % 100:02d}" if cents % 100 else "") + "\u00a0€"


def _pay(token, move, lang):
    """Un remboursement à faire : combien, à qui, comment, puis le signaler."""
    name = escape(move["name"])
    how = ""
    if move["pay_to"]:
        how += f"""<p>{tr(lang, "Avec Wero : ouvrez l'application de votre banque ou Wero, choisissez d'envoyer de l'argent, puis indiquez ce contact.")}</p>
<p class="url">{escape(move["pay_to"])}</p>"""
    if move["pay_pal"]:
        amount = f"{move['amount'] // 100}" + (f".{move['amount'] % 100:02d}" if move["amount"] % 100 else "")
        how += f'<p><a class="button" href="https://paypal.me/{escape(move["pay_pal"])}/{amount}EUR" target="_blank" rel="noopener noreferrer">{tr(lang, "Payer avec PayPal")}</a> <small>paypal.me/{escape(move["pay_pal"])}</small></p>'
    if move["pay_url"]:
        how += f'<p><a class="button" href="{escape(move["pay_url"])}" target="_blank" rel="noopener noreferrer">{tr(lang, "Payer avec le lien de {name}", name=name)}</a> <small>{escape(urlsplit(move["pay_url"]).hostname or "")}</small></p>'
    return f"""<div class="due"><p class="sum">{tr(lang, "À payer à {name}", name=name)} <strong>{euros(move["amount"], lang)}</strong></p>
{how or f'<p>{tr(lang, "Voyez avec {name} comment payer : espèces, virement, Wero.", name=name)}</p>'}
<form method="post" action="{escape(token)}/paiement/{move["id"]}"><input type="hidden" name="montant" value="{move["amount"]}"><button class="button light">{tr(lang, "J'ai payé")}</button></form>
<p class="small">{tr(lang, "À toucher une fois l'argent envoyé : ce bouton prévient, il ne paie pas.")}</p></div>"""


def _cost(cost, lang):
    total = euros(cost["amount"], lang)
    if not cost["due"]:
        about = tr(lang, "{amount} en tout, pas encore payé.", amount=total)
    elif cost["gather"]:
        about = tr(lang, "{amount} en tout, pas encore payé : {name} collecte les parts pour payer." if cost["payer"] else "{amount} en tout, pas encore payé : vous collectez les parts pour payer.", amount=total, name=escape(cost["payer"]))
    elif cost["payer"]:
        about = tr(lang, "{amount} en tout, payé par {name}." if cost["paid"] else "{amount} en tout, avancé par {name}.", amount=total, name=escape(cost["payer"]))
    else:
        about = tr(lang, "{amount} en tout, payé par vous." if cost["paid"] else "{amount} en tout, avancé par vous.", amount=total)
    if cost["parts"] == cost["of"]:
        about += " " + tr(lang, "Entièrement à votre charge.")
    elif cost["share"]:
        about += " " + tr(lang, "Vous comptez pour {mine} sur {all}.", mine=cost["parts"], all=cost["of"])
    return f'<li{"" if cost["due"] else " class=later"}><span>{escape(cost["label"])}<small>{about}</small></span><b>{euros(cost["share"], lang)}</b></li>'


def _refund(share, token, lang, state, host):
    """Pour qui a avancé de l'argent : comment le lui rendre."""
    status = {"ok": f'<p class="ok" role="status">{tr(lang, "C'est enregistré.")}</p>', "ko": f'<p class="error" role="alert">{tr(lang, "Non enregistré. Pour PayPal, donnez votre nom PayPal.Me, pas une adresse mail. Un autre lien doit commencer par https://.")}</p>'}.get(state, "")
    return f"""<h3>{tr(lang, "Comment vous rembourser")}</h3>{status}<p>{tr(lang, "Visible seulement par {name} et par les personnes qui vous doivent de l'argent.", name=host)}</p>
<form method="post" action="{escape(token)}/remboursement"><label for="wero">{tr(lang, "Votre téléphone ou mail Wero")} <small>{tr(lang, "facultatif")}</small><input id="wero" name="wero" type="text" maxlength="200" value="{escape(share["pay_to"])}"></label>
<label for="paypal">{tr(lang, "Votre nom ou lien PayPal.Me")} <small>{tr(lang, "facultatif")}</small><input id="paypal" name="paypal" type="text" maxlength="200" value="{escape(share["pay_pal"])}"></label>
<label for="lien">{tr(lang, "Un autre lien de paiement")} <small>{tr(lang, "facultatif")}</small><input id="lien" name="lien" type="text" inputmode="url" autocapitalize="none" spellcheck="false" maxlength="500" value="{escape(share["pay_url"])}"></label>
<button class="button light">{tr(lang, "Enregistrer")}</button></form>"""


def _share(share, token, lang, state, host):
    """Partage des frais : d'abord ce qu'il y a à faire, puis d'où vient le montant."""
    todo = "".join(_pay(token, m, lang) for m in share["moves"] if m["out"])
    todo += "".join(f'<p>{tr(lang, "{name} vous doit {amount}.", amount=f"<strong>{euros(m['amount'], lang)}</strong>", name=escape(m["name"]))}</p>' for m in share["moves"] if not m["out"])
    if share["coming"]:
        todo += f"""<div class="due later"><p class="sum">{tr(lang, "Votre part sera de")} <strong>{euros(share["coming"], lang)}</strong></p></div>"""
    todo = todo or f'<p class="ok">{tr(lang, "Vous n'avez rien à payer pour le moment.")}</p>'
    rows = ([(tr(lang, "Votre part déjà demandée"), share["owed"])] if share["owed"] else []) + ([(tr(lang, "Ce que vous avez payé ou allez payer"), share["paid"])] if share["paid"] else [])
    for d in share["done"]:
        label = tr(lang, "Versé à {name}" if d["out"] else "Versé par {name}", name=escape(d["name"]))
        rows.append((label + (f' <small>{tr(lang, "annoncé, à vérifier")}</small>' if d["declared"] else ""), d["amount"]))
    sums = "".join(f"<li><span>{label}</span><b>{euros(amount, lang)}</b></li>" for label, amount in rows)
    sums = f'<h3>{tr(lang, "Vos comptes")}</h3><ul class="costs">{sums}</ul>' if sums else ""
    return f"""<section id="frais"><h2>{tr(lang, "Partage des frais")}</h2><p>{tr(lang, "Certaines dépenses de la fête sont partagées. Voici celles qui vous concernent et ce qu'il vous reste à faire.")}</p>{todo}{_refund(share, token, lang, state, host) if share["lent"] else ""}
<h3>{tr(lang, "Votre part dans chaque dépense")}</h3><ul class="costs">{"".join(_cost(c, lang) for c in share["costs"])}</ul>
{sums}</section>"""


def split_diets(text):
    """Régimes de la liste reconnus dans le texte enregistré, et le reste."""
    known, rest = {d.casefold(): d for d in DIETS}, []
    ticked = set()
    for part in text.split(", "):
        if part.casefold() in known:
            ticked.add(known[part.casefold()])
        elif part:
            rest.append(part)
    return ticked, ", ".join(rest)


def join_diets(ticked, rest):
    """Un seul texte, en français, pour l'organisateur et l'export."""
    return ", ".join([d for d in DIETS if d in ticked] + ([rest] if rest else []))[:500]


def _map(place, lang):
    """Simple lien : rien n'est demandé au service de cartes tant que l'invité ne l'ouvre pas."""
    query = quote(" ".join(place.split()), safe="")
    return f'<a class="map" href="https://www.google.com/maps/search/?api=1&amp;query={query}" target="_blank" rel="noopener noreferrer">{tr(lang, "Voir sur la carte")}</a>'


def _facts(event, lang, hidden=False):
    """Date et lieu. hidden : le lieu existe mais attend la validation de l'inscription."""
    date_, place = when(event, lang), tr(lang, "Communiqué quand votre inscription sera confirmée" if event["join_check"] else "Communiqué après votre inscription") if hidden else event["place"]
    rows = ((tr(lang, "Quand"), date_[:1].upper() + date_[1:], ""), (tr(lang, "Où"), place, "" if hidden else _map(place, lang)))
    facts = "".join(f"<div><dt>{label}</dt><dd>{_lines(text)}{more}</dd></div>" for label, text, more in rows if text)
    return f"<dl>{facts}</dl>" if facts else ""


def _words(event):
    return (f'<p class="message">{_lines(event["message"])}</p>' if event["message"] else "") + (f'<p class="host">{escape(event["host"])}</p>' if event["host"] else "")


def _bar(event):
    """En-tête réduit, caché derrière le grand et découvert quand celui-ci défile."""
    return f'<div class="mini" aria-hidden="true">{escape(event["title"])}</div>'


MOON = "M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z"
SUN = "M12 7.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9zM12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"


def _switch(token, lang):
    to, label = ("fr", "Français") if lang == "en" else ("en", "English")
    # Les deux liens jour et nuit sont dans la page ; la feuille de style montre celui qui change quelque chose.
    looks = "".join(f'''<a class="look {look}" href="{escape(token)}?mode={look}" title="{tr(lang, say)}" aria-label="{tr(lang, say)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="{icon}"/></svg></a>'''
                    for look, say, icon in (("nuit", "Passer en mode nuit", MOON), ("jour", "Passer en mode jour", SUN)))
    return f'<div class="tools"><a href="{escape(token)}?lang={to}" lang="{to}" hreflang="{to}">{label}</a>{looks}</div>'


def _contact(event, lang):
    return f'<p class="contact">{tr(lang, "Une question ? {contact}", contact=_lines(event["contact"]))}</p>' if event["contact"] else ""


def _limit(event, lang):
    return f'<p>{tr(lang, "Merci de répondre avant le {day}.", day=f"<strong>{long_day(event['deadline'], lang)}</strong>")}</p>' if event["deadline"] else ""


def _og(event, lang, image=""):
    more = f'<meta property="og:image" content="{escape(image)}">' if image else ""
    return more + f'<meta property="og:title" content="{escape(event["title"])}"><meta property="og:description" content="{escape(when(event, lang) or "Invitation")}">'


def _ask(event, lang):
    if event["ask"]:
        return escape(event["ask"])
    return tr(lang, "Un mot pour {name}", name=_host(event, lang))


def _must(lang):
    return f'<em class="must">{tr(lang, "obligatoire")}</em>'


def _reply(event, v, lang):
    """Champs communs à l'inscription et à la réponse."""
    radios = "".join(f'<label class="choice"><input type="radio" name="answer" value="{k}" required{" checked" if v["answer"] == k else ""}><span>{tr(lang, t)}</span></label>'
                     for k, t in ANSWERS.items())
    ticked, rest = split_diets(v["diet"])
    diets = "".join(
        f'<p class="group">{tr(lang, title)}</p><div class="chips">' + "".join(
            f'<label><input type="checkbox" name="regime" value="{d}"{" checked" if d in ticked else ""} aria-label="{tr(lang, d)}"><span>{tr(lang, short)}</span></label>'
            for d, short in group.items()) + "</div>" for title, group in DIET_GROUPS.items())
    return f"""<fieldset><legend>{tr(lang, "Votre réponse")} {_must(lang)}</legend>{radios}</fieldset>
<div class="counts">{_counter("adults", tr(lang, "Adultes"), v["adults"])}{_counter("children", tr(lang, "Enfants"), v["children"])}</div>
<details class="diets"{" open" if ticked or rest else ""}><summary>{tr(lang, "Régimes et allergies")} <small>{tr(lang, "facultatif")}</small></summary>{diets}
<label class="more" for="diet">{tr(lang, "Autre allergie ou précision")} <small>{tr(lang, "par exemple pour qui")}</small><input id="diet" name="diet" type="text" maxlength="250" value="{escape(" ".join(rest.split()))}"></label></details>
<label for="comment">{_ask(event, lang)} <small>{tr(lang, "facultatif")}</small><textarea id="comment" name="comment" rows="3" maxlength="1000">{escape(v["comment"])}</textarea></label>"""


def asks_date_first(event, polls):
    """Date à choisir par sondage : on vote d'abord, on répond ensuite."""
    return not event["day"] and any(p["kind"] == "date" for p in polls)


NEW = {"name": "", "reach": "", "answer": "", "adults": 1, "children": 0, "diet": "", "comment": ""}


def join(event, lang="fr", closed=False, polls=(), known="", once="", error="", values=None, css="../style.css", photo="", site=""):
    """Page du lien commun : la personne s'inscrit et reçoit son lien personnel. known : lien de l'inscription déjà faite sur cet appareil."""
    token, v = event["join_token"], NEW | (values or {})
    about = _words(event) + _facts(event, lang, bool(event["place"]) and not event["join_place"])
    head = f"""<header><p>{tr(lang, "Vous êtes invités")}</p><h1>{escape(event["title"])}</h1></header>{_bar(event)}{f"<section>{about}</section>" if about else ""}"""
    where = lodging.section(event, v | {"answer": ""}, lang, _host(event, lang), joined=False) if event["lodging_join"] else ""
    again = f"""<section><h2>{tr(lang, "Déjà inscrit sur cet appareil")}</h2><p><a class="button" href="../i/{escape(known)}">{tr(lang, "Voir ou modifier ma réponse")}</a></p>
<p class="small">{tr(lang, "Pour inscrire quelqu'un d'autre, remplissez le formulaire ci-dessous.")}</p></section>""" if known and not closed else ""
    if closed:
        form = f'<section><h2>{tr(lang, "Les réponses sont closes")}</h2><p>{tr(lang, "Pour un changement, contactez {name}.", name=_host(event, lang))}</p>{_contact(event, lang)}</section>'
    else:
        first = asks_date_first(event, polls)
        status = f'<p class="error" role="alert">{escape(tr(lang, error))}</p>' if error else ""
        hint = f'<p>{tr(lang, "La date n'est pas encore fixée. Inscrivez-vous, puis donnez votre avis dans le sondage.")}</p>' if first else _limit(event, lang)
        stay = {"name": _host(event, lang)}
        reach = f'{_must(lang)} <small>{tr(lang, "pour rester en contact avec {name}", **stay)}</small>' if event["join_reach"] else f'<small>{tr(lang, "facultatif, pour rester en contact avec {name}", **stay)}</small>'
        form = f"""<section id="reponse"><h2>{tr(lang, "Inscrivez-vous")}</h2>{status}{hint}
<form method="post" action="{escape(token)}"><input type="hidden" name="once" value="{escape(once)}">
<label for="name">{tr(lang, "Votre nom ou celui de votre foyer")} {_must(lang)}<input id="name" name="name" type="text" required maxlength="120" autocomplete="name" value="{escape(v["name"])}"></label>
<label for="reach">{tr(lang, "Téléphone ou adresse mail")} {reach}<input id="reach" name="reach" type="text"{" required" if event["join_reach"] else ""} maxlength="200" value="{escape(v["reach"])}"></label>
{"" if first else _reply(event, v, lang)}
<button class="button">{tr(lang, "M'inscrire")}</button></form>{_contact(event, lang)}
<p class="small">{tr(lang, "Une seule inscription par foyer suffit. Vos réponses servent uniquement à organiser cette fête.")}</p></section>"""
    return _document(event["title"], event["theme"], css, head + again + form + where, _og(event, lang, site and photo and site + photo), lang, photo, event["frame"], _switch(token, lang))


def _keep(house, link, sending, lang):
    """Lien personnel à garder, juste après l'inscription : adresse, QR code et envoi éventuel, sending = (canal, déjà parti)."""
    if not link:
        return f'<p>{tr(lang, "Gardez l'adresse de cette page : c'est votre lien personnel, pour voir ou modifier votre réponse.")}</p>'
    sent = ""
    if sending:
        by, done = sending
        text = "Ce lien vous a été envoyé par {by}, à {to}." if done else "Ce lien va aussi vous être envoyé par {by}, à {to}."
        sent = f'<p class="ok">{tr(lang, text, by="SMS" if by == "sms" else tr(lang, "mail"), to=escape(house["phone" if by == "sms" else "email"]))}</p>'
    return f"""<h3>{tr(lang, "Gardez votre lien personnel")}</h3>{sent}<p>{tr(lang, "Il sert à voir ou modifier votre réponse. Ne le partagez pas. Pour le copier, appuyez longtemps dessus.")}</p>
<p class="url">{escape(link)}</p>
<img class="qr" src="{escape(house["token"])}/qr.png" alt="{tr(lang, "QR code de votre lien personnel")}"><p class="small">{tr(lang, "Photographiez ce code avec un autre appareil pour y ouvrir votre page.")}</p>"""


def invitation(event, house, closed=False, saved=False, error="", css="../style.css", values=None, polls=(), share=None, poll_ok="", poll_ko="",
               lang="fr", switch=False, link="", sending=None, photo="", site="", fresh=False):
    pending = bool(house.get("pending"))
    v = values or {"answer": house["answer"], "adults": house["r_adults"] if house["answer"] in ("oui", "peutetre") else house["adults"],
                   "children": house["r_children"] if house["answer"] in ("oui", "peutetre") else house["children"], "diet": house["diet"],
                   "comment": house["comment"]}
    calendar = f'<p><a class="button light" href="{escape(house["token"])}/fete.ics">{tr(lang, "Ajouter à mon agenda")}</a></p>' if event["day"] else ""
    about = _words(event) + _facts(event, lang, pending and bool(event["place"]) and not event["join_place"]) + calendar
    head = f"""<header><p class="for">{tr(lang, "Invitation pour {name}", name=escape(house["name"]))}</p><h1>{escape(event["title"])}</h1></header>{_bar(event)}{f"<section>{about}</section>" if about else ""}"""
    if pending or fresh:
        title, state = ("Inscription en attente", "Merci, c'est bien noté. Il reste à {name} à confirmer votre inscription : revenez sur cette page pour voir la suite.") if pending else ("C'est noté, merci !", "Votre inscription est enregistrée.")
        head += f"""<section id="inscription"><h2>{tr(lang, title)}</h2><p>{tr(lang, state, name=_host(event, lang))}</p>{_keep(house, link, sending, lang)}</section>"""
    elif house.get("accepted"):
        head += f"""<section id="inscription"><h2>{tr(lang, "Inscription confirmée")}</h2><p>{tr(lang, "Votre inscription est confirmée par {name}.", name=_host(event, lang))}</p></section>"""
    contact = _contact(event, lang)
    if closed:
        given = f' {tr(lang, "Votre réponse :")} <strong>{tr(lang, ANSWERS[house["answer"]])}</strong>.' if house["answer"] else ""
        form = f'<section><h2>{tr(lang, "Les réponses sont closes")}</h2><p>{tr(lang, "Pour un changement, contactez {name}.", name=_host(event, lang))}{given}</p>{contact}</section>'
    elif not house["answer"] and asks_date_first(event, polls):
        form = f'<section><h2>{tr(lang, "Serez-vous là ?")}</h2><p>{tr(lang, NO_DATE)}</p>{contact}</section>'
    else:
        status = f'<p class="ok" role="status">{tr(lang, "Merci, votre réponse est enregistrée. Vous pouvez la modifier ici à tout moment.")}</p>' if saved else ""
        status += f'<p class="error" role="alert">{escape(tr(lang, error))}</p>' if error else ""
        form = f"""<section id="reponse"><h2>{tr(lang, "Serez-vous là ?")}</h2>{status}{_limit(event, lang)}
<form method="post" action="{escape(house["token"])}">{_reply(event, v, lang)}
<button class="button">{tr(lang, "Modifier ma réponse" if house["answer"] else "Envoyer ma réponse")}</button></form>{contact}
<p class="small">{tr(lang, "Ce lien est personnel : ne le transférez pas. Vos réponses servent uniquement à organiser cette fête.")}</p></section>"""
    where = "" if pending and not event["lodging_join"] else lodging.section(event, house, lang, _host(event, lang), joined=not pending)
    asks = "" if closed else "".join(_poll(p, house, lang, "ok" if poll_ok == f"s{p['id']}" else "ko" if poll_ko == f"s{p['id']}" else "") for p in polls)
    device = f"""<section><details><summary>{tr(lang, "Ouvrir cette page sur un autre appareil")}</summary><p>{tr(lang, "Photographiez ce code avec l'autre appareil. Il contient votre lien personnel : ne le partagez pas.")}</p>
<img class="qr" src="{escape(house["token"])}/qr.png" alt="{tr(lang, "QR code de votre lien personnel")}" loading="lazy"></details></section>""" if link and not (pending or fresh) else ""
    return _document(event["title"], event["theme"], css, head + asks + form + where + (_share(share, house["token"], lang, "ok" if poll_ok == "lien" else "ko" if poll_ko == "lien" else "", _host(event, lang)) if share else "") + device, _og(event, lang, site and photo and site + photo), lang, photo, event["frame"],
                     _switch(house["token"], lang) if switch else "")


def subject(event, kind):
    return tr(event["lang"], {"rappel": "Rappel : {title}", "sondage": "Votre avis : {title}", "inscription": "Votre inscription : {title}"}.get(kind, "Invitation : {title}"), title=event["title"])


def _color(event):
    return THEMES.get(event["theme"], THEMES["nuit"])


def _para(text, style=""):
    return f'<p style="margin:0 0 16px;{style}">{_lines(text)}</p>' if text else ""


def _frame(event, body):
    """Mise en page d'un mail."""
    return f"""<!DOCTYPE html><html lang="{event["lang"]}"><head><meta charset="utf-8"></head><body style="margin:0;padding:24px 12px;background:#f3f3f6;font-family:Arial,sans-serif;font-size:16px;line-height:1.5;color:#20212b">
<div style="max-width:560px;margin:0 auto;background:#fff;border-radius:12px;overflow:hidden"><div style="background:{_color(event)};color:#fff;padding:26px 28px;font-size:24px;font-weight:bold">{escape(event["title"])}</div>
<div style="padding:26px 28px">{body}</div></div></body></html>"""


def letter(event, kind, text, link):
    """Mail à un seul foyer, avec le texte relu par l'organisateur : (objet, texte, html)."""
    shown = escape(link)
    body = _para(text).replace(shown, f'<a href="{shown}" style="color:{_color(event)};overflow-wrap:anywhere">{shown}</a>') if link else _para(text)
    return subject(event, kind), text + "\n", _frame(event, body)


def mail(event, house, kind, link, questions=()):
    """Renvoie (objet, texte, html), dans la langue choisie pour la fête."""
    lang, remind, poll = event["lang"], kind == "rappel", kind == "sondage"
    intro = tr(lang, "Nous n'avons pas encore votre réponse, et elle nous aide à tout préparer.") if remind else event["message"] or tr(lang, "Vous avez une invitation !")
    ask = tr(lang, "Merci de nous dire{until} si vous serez là :", until=_until(event))
    if poll:
        intro = tr(lang, "Nous préparons la fête et nous aimerions votre avis :") + "\n" + "\n".join(questions)
        ask = tr(lang, "Quelques secondes suffisent pour voter :")
    hello, private = tr(lang, "Bonjour {name},", name=house["name"]), tr(lang, "Ce lien est personnel, merci de ne pas le transférer.")
    button, place = tr(lang, "Donner mon avis" if poll else "Voir l'invitation et répondre"), event["place"]
    if kind == "inscription":  # adresse saisie par un inconnu : aucun texte de sa part, et pas de lieu avant la validation
        hello, place, button = tr(lang, "Bonjour,"), "", tr(lang, "Voir ma réponse")
        intro, ask = tr(lang, "Votre inscription est bien reçue."), tr(lang, "Voici votre lien personnel, pour voir ou modifier votre réponse :")
        private += " " + tr(lang, "Si vous ne vous êtes pas inscrit, ignorez ce message.")
    end = tr(lang, "Une question ? {contact}", contact=event["contact"]) if event["contact"] else ""
    date_ = when(event, lang)
    facts = [t for t in (date_[:1].upper() + date_[1:], place) if t]
    text = "\n\n".join(p for p in (hello, intro, event["title"] + "".join("\n" + f for f in facts), f"{ask}\n{link}", end, event["host"], private) if p) + "\n"
    button = f'<p style="margin:0 0 20px"><a href="{escape(link)}" style="display:inline-block;background:{_color(event)};color:#fff;text-decoration:none;font-weight:bold;padding:13px 22px;border-radius:8px">{button}</a></p>'
    html = _frame(event, f"""{_para(hello)}{_para(intro)}{_para(chr(10).join(facts), "font-weight:bold")}{_para(ask)}
{button}
{_para(end)}{_para(event["host"])}<p style="margin:0;color:#62647a;font-size:13px">{private}</p>""")
    return subject(event, kind), text, html


def _until(event):
    return tr(event["lang"], " avant le {day}", day=long_day(event["deadline"], event["lang"])) if event["deadline"] else ""


def short(event, house, kind, link):
    """Message court, pour un SMS ou une messagerie."""
    lang = event["lang"]
    date_ = when(event, lang)
    if kind == "invitation" and event["sms_text"]:
        words = {"nom": house["name"], "fete": event["title"], "date": date_, "lien": link}
        return re.sub(r"\{(nom|fete|date|lien)\}", lambda m: words[m[1]], event["sms_text"])
    if kind == "inscription":  # numéro saisi par un inconnu : aucun texte de sa part
        return tr(lang, "Inscription reçue : {title}. Votre lien personnel, à garder : {link}", title=event["title"], link=link)
    party = event["title"] + (f", {date_}" if date_ else "")
    text = {"invitation": "voici votre invitation : {party}. Dites-nous{until} si vous serez là : {link}",
            "rappel": "nous n'avons pas encore votre réponse pour {party}. Merci de nous dire{until} si vous serez là : {link}",
            "sondage": "nous préparons {title} et nous aimerions votre avis. Votez ici : {link}"}[kind]
    return tr(lang, "Bonjour {name},", name=house["name"]) + " " + tr(lang, text, party=party, until=_until(event), link=link, title=event["title"])


def common(event, link, coming):
    """Messages à partager avec le lien commun : invitation, puis relance avec le nombre de personnes qui ont dit oui."""
    lang, date_ = event["lang"], when(event, event["lang"])
    party = event["title"] + (f", {date_}" if date_ else "")
    texts = {"invitation": tr(lang, "Vous êtes invités : {party}. Inscrivez-vous{until} ici : {link}", party=party, until=_until(event), link=link)}
    if coming > 1:
        texts["relance"] = tr(lang, "Déjà {n} personnes ont dit oui pour {party}. Pas encore inscrit ? C'est ici{until} : {link}", n=coming, party=party, until=_until(event), link=link)
    return texts


def _ics(text):
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _fold(line):
    """Lignes de 75 octets au plus, sans couper un caractère (RFC 5545, 3.1)."""
    out, size = "", 0
    for c in line:
        n = len(c.encode())
        if size + n > 74:
            out, size = out + "\r\n ", 1
        out, size = out + c, size + n
    return out


def ics(event, house):
    last = event["end_day"] or event["day"]
    utc = lambda d: d.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # noqa: E731  (heure locale du serveur, variable TZ)
    next_day = datetime.fromisoformat(last) + timedelta(days=1)
    if event["start"]:
        start = datetime.fromisoformat(f"{event['day']}T{event['start']}")
        if event["stop"]:
            stop = datetime.fromisoformat(f"{last}T{event['stop']}")
            stop += timedelta(days=stop <= start)  # une fête qui finit après minuit
        else:
            stop = next_day if event["end_day"] else start + timedelta(hours=4)
        span = [f"DTSTART:{utc(start)}", f"DTEND:{utc(stop)}"]
    else:  # sans heure de début, journées entières ; la date de fin est exclue (RFC 5545, 3.6.1)
        span = [f"DTSTART;VALUE=DATE:{event['day'].replace('-', '')}", f"DTEND;VALUE=DATE:{next_day:%Y%m%d}"]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Nidobyte//NidoParty//FR", "BEGIN:VEVENT", f"UID:fete-{event['id']}-{house['id']}-{int(event['created'])}@nidoparty",
             f"DTSTAMP:{utc(datetime.now())}", *span, f"SUMMARY:{_ics(event['title'])}"]
    if event["place"]:
        lines.append(f"LOCATION:{_ics(event['place'])}")
    return "\r\n".join(map(_fold, lines + ["END:VEVENT", "END:VCALENDAR"])) + "\r\n"
