"""Où dormir : adresses conseillées par l'hôte et liens de recherche. Rien n'est demandé à ces sites tant que l'invité n'ouvre pas un lien."""

from __future__ import annotations

import re
from datetime import date, timedelta
from html import escape
from urllib.parse import quote, urlencode, urlsplit

from .texts import tr

LINK = re.compile(r"https?://[^\s<>\"]*[^\s<>\".,;:!?)]")
GITES = {"Gîtes": 36172, "Chambres d'hôtes": 36174}  # types de la liste par département de gites-de-france.com


def department(town):
    """Département français d'après le code postal. Vide sans code, ou si un autre pays est écrit après une virgule."""
    code = re.match(r"(\d{5})\b", town)
    place, _, country = town.partition(",")
    if not code or country.strip().lower() not in ("", "france"):
        return ""
    code = code[1]
    if code[:2] == "20":
        return "2A" if code[2] in "01" else "2B"
    if code[:2] == "97":
        return code[:3] if code[2] in "12346" else ""
    return code[:2] if "01" <= code[:2] <= "95" else ""


def stay(event):
    """Arrivée le premier jour, départ le dernier, ou le lendemain d'une fête d'un jour."""
    if not event["day"]:
        return None
    first = date.fromisoformat(event["day"])
    return first, date.fromisoformat(event["end_day"]) if event["end_day"] else first + timedelta(days=1)


def searches(town, dates, adults, children, lang):
    """(ce qu'on cherche, site, adresse). Seuls la ville, les dates et le nombre de personnes partent, jamais l'adresse de la fête."""
    adults, days = max(adults, 1), [d.isoformat() for d in dates or ()]
    when = dict(zip(("checkin", "checkout"), days))
    maps = lambda what: "https://www.google.com/maps/search/?" + urlencode({"api": 1, "query": f"{what} {town}"})  # noqa: E731
    booking = "https://www.booking.com/searchresults.html?" + urlencode({"ss": town, **when, "group_adults": adults, "group_children": children, "no_rooms": 1})
    airbnb = f"https://www.airbnb.{'com' if lang == 'en' else 'fr'}/s/{quote(town, safe='')}/homes?" + urlencode({**when, "adults": adults, "children": children})
    dep = department(town)
    found = [("Hôtels", "Booking", booking), ("Hôtels", "Google Maps", maps(tr(lang, "Hôtels"))), ("Maisons et appartements", "Airbnb", airbnb)]
    for what, kind in GITES.items():
        found.append((what, "Gîtes de France", f"https://www.gites-de-france.com/fr/towns?dep={dep}&type={kind}") if dep else (what, "Google Maps", maps(tr(lang, what))))
    return [*found, ("Campings", "Google Maps", maps(tr(lang, "Campings")))]


def _away(url, text, css=""):
    return f'<a{css} href="{escape(url)}" target="_blank" rel="noopener noreferrer">{text}</a>'


def _line(text):
    """Une adresse conseillée : son lien devient cliquable, réduit au nom du site."""
    out, end = "", 0
    for found in LINK.finditer(text):
        try:
            name = urlsplit(found[0]).hostname or found[0]
        except ValueError:
            name = found[0]
        out, end = out + escape(text[end:found.start()]) + _away(found[0], escape(name.removeprefix("www."))), found.end()
    return out + escape(text[end:])


def section(event, house, lang, host):
    """host : nom de l'hôte, déjà échappé."""
    dates = stay(event)
    if not event["lodging"] or house["answer"] == "non" or dates and dates[1] < date.today():
        return ""
    advice, town = [_line(t.strip()) for t in event["lodging_list"].splitlines() if t.strip()], " ".join(event["lodging_town"].split())
    body = ""
    if advice:
        body += f'<h3>{tr(lang, "Conseillé par {name}", name=host)}</h3><ul class="advice">{"".join(f"<li>{a}</li>" for a in advice)}</ul>'
    if town:
        came = house["answer"] in ("oui", "peutetre")
        adults, children = (house["r_adults"], house["r_children"]) if came else (house["adults"], house["children"])
        links = "".join(_away(url, f"<span>{tr(lang, what)}</span><small>{site}</small>", ' class="stay"') for what, site, url in searches(town, dates, adults, children, lang))
        note = "Ces liens ouvrent d'autres sites. Vérifiez les dates et le nombre de personnes avant de réserver."
        body += f'<h3>{tr(lang, "Chercher près de {town}", town=escape(town))}</h3><div class="stays">{links}</div><p class="small">{tr(lang, note)}</p>'
    return f'<section id="dormir"><h2>{tr(lang, "Où dormir")}</h2>{body}</section>' if body else ""
