"""Contenu vu par les invités : page d'invitation, mails et fichier d'agenda."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from html import escape

DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
THEMES = {"nuit": "#3b3b98", "jardin": "#1f6b45", "corail": "#b0402b", "prune": "#7a2e6b"}
ANSWERS = {"oui": "Oui, avec plaisir", "peutetre": "Peut-être", "non": "Non, pas cette fois"}


def long_day(iso):
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    return f"{DAYS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MONTHS[d.month - 1]} {d.year}"


def hours(event):
    clock = lambda t: re.sub(r"h00$", "h", t.replace(":", "h").removeprefix("0"))  # noqa: E731
    if not event["start"]:
        return ""
    return f"de {clock(event['start'])} à {clock(event['stop'])}" if event["stop"] else f"à partir de {clock(event['start'])}"


def when(event):
    return " ".join(p for p in (long_day(event["day"]), hours(event)) if p)


def _lines(text):
    return "<br>".join(escape(text).splitlines())


def _document(title, theme, css, body, extra=""):
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>{escape(title)}</title>{extra}
<link rel="stylesheet" href="{css}"></head><body class="{escape(theme)}"><main>{body}</main></body></html>"""


def notice(title, text, css="../style.css"):
    return _document(title, "nuit", css, f'<header><h1>{escape(title)}</h1></header><section><p>{escape(text)}</p></section>')


def _counter(name, label, value):
    return f'<label for="{name}">{label}<input id="{name}" name="{name}" type="number" inputmode="numeric" min="0" max="50" required value="{value}"></label>'


def option_label(poll, label):
    return long_day(label).capitalize() if poll["kind"] == "date" else label


def _poll(poll, house, state=""):
    mine, voted = {o["id"] for o in poll["options"] if house["id"] in o["voters"]}, house["id"] in poll["voted"]
    kind = "checkbox" if poll["multiple"] else "radio"

    def choice(value, label, checked, count=""):
        return (f'<label class="choice"><input type="{kind}" name="choix" value="{value}"{" required" if kind == "radio" else ""}{" checked" if checked else ""}>'
                f'<span>{escape(label)}</span>{count}</label>')
    rows = "".join(choice(o["id"], option_label(poll, o["label"]), o["id"] in mine,
                          f'<small>{len(o["voters"])} voix</small>' if poll["show_results"] else "") for o in poll["options"])
    rows += choice(0, "Aucun ne me convient", voted and not mine)
    status = {"ok": '<p class="ok" role="status">Merci, votre vote est enregistré. Vous pouvez le modifier ici.</p>' if voted else "",
              "ko": '<p class="error" role="alert">Vote non enregistré : cochez au moins un choix, ou seulement « Aucun ne me convient ».</p>'}.get(state, "")
    return f"""<section id="sondage-{poll["id"]}"><h2>{escape(poll["question"])}</h2>{status}
<form method="post" action="{escape(house["token"])}/sondage/{poll["id"]}"><fieldset><legend>{"Cochez tout ce qui vous convient" if poll["multiple"] else "Un seul choix"}</legend>{rows}</fieldset>
<button class="button">{"Modifier mon vote" if voted else "Voter"}</button></form></section>"""


def euros(cents):
    whole = f"{cents // 100:,}".replace(",", "\u202f")
    return whole + (f",{cents % 100:02d}" if cents % 100 else "") + "\u00a0€"


def _share(share):
    moves = "".join(f"<p>Vous devez <strong>{euros(amount)}</strong> à {escape(name)}.</p>" if out else f"<p>{escape(name)} vous doit <strong>{euros(amount)}</strong>.</p>"
                    for out, name, amount in share["moves"])
    return f"""<section><h2>Partage des frais</h2>{moves or "<p>Tout est réglé pour vous.</p>"}
<p class="small">Votre part est de {euros(share["owed"])}, vous avez avancé {euros(share["paid"])}.</p></section>"""


def invitation(event, house, closed=False, saved=False, error="", css="../style.css", values=None, polls=(), share=None, poll_ok="", poll_ko=""):
    v = values or {"answer": house["answer"], "adults": house["r_adults"] if house["answer"] in ("oui", "peutetre") else house["adults"],
                   "children": house["r_children"] if house["answer"] in ("oui", "peutetre") else house["children"], "diet": house["diet"],
                   "comment": house["comment"]}
    facts = "".join(f"<div><dt>{label}</dt><dd>{_lines(text)}</dd></div>" for label, text in (
        ("Quand", when(event)[:1].upper() + when(event)[1:]), ("Où", event["place"])) if text)
    calendar = f'<p><a class="button light" href="{escape(house["token"])}/fete.ics">Ajouter à mon agenda</a></p>' if event["day"] and event["start"] else ""
    message = f'<p class="message">{_lines(event["message"])}</p>' if event["message"] else ""
    host = f'<p class="host">{escape(event["host"])}</p>' if event["host"] else ""
    about = message + host + (f"<dl>{facts}</dl>" if facts else "") + calendar
    head = f"""<header><p>Invitation pour {escape(house["name"])}</p><h1>{escape(event["title"])}</h1></header>{f"<section>{about}</section>" if about else ""}"""
    contact = f'<p class="contact">Une question ? {_lines(event["contact"])}</p>' if event["contact"] else ""
    if closed:
        given = f' Votre réponse : <strong>{ANSWERS[house["answer"]]}</strong>.' if house["answer"] else ""
        form = f'<section><h2>Les réponses sont closes</h2><p>Pour un changement, contactez l\'organisateur.{given}</p>{contact}</section>'
    elif not event["day"] and not house["answer"] and any(p["kind"] == "date" for p in polls):
        form = f'<section><h2>Serez-vous là ?</h2><p>La date n\'est pas encore fixée. Donnez votre avis dans le sondage, vous répondrez ensuite.</p>{contact}</section>'
    else:
        radios = "".join(f'<label class="choice"><input type="radio" name="answer" value="{k}" required{" checked" if v["answer"] == k else ""}><span>{t}</span></label>'
                         for k, t in ANSWERS.items())
        status = '<p class="ok" role="status">Merci, votre réponse est enregistrée. Vous pouvez la modifier ici à tout moment.</p>' if saved else ""
        status += f'<p class="error" role="alert">{escape(error)}</p>' if error else ""
        limit = f'<p>Merci de répondre avant le <strong>{long_day(event["deadline"])}</strong>.</p>' if event["deadline"] else ""
        form = f"""<section id="reponse"><h2>Serez-vous là ?</h2>{status}{limit}
<form method="post" action="{escape(house["token"])}"><fieldset><legend>Votre réponse</legend>{radios}</fieldset>
<div class="counts">{_counter("adults", "Adultes", v["adults"])}{_counter("children", "Enfants", v["children"])}</div>
<label for="diet">Régimes ou allergies <small>facultatif</small><textarea id="diet" name="diet" rows="2" maxlength="500">{escape(v["diet"])}</textarea></label>
<label for="comment">Un mot pour l'organisateur <small>facultatif</small><textarea id="comment" name="comment" rows="3" maxlength="1000">{escape(v["comment"])}</textarea></label>
<button class="button">{"Modifier ma réponse" if house["answer"] else "Envoyer ma réponse"}</button></form>{contact}
<p class="small">Ce lien est personnel : ne le transférez pas. Vos réponses servent uniquement à organiser cette fête.</p></section>"""
    asks = "" if closed else "".join(_poll(p, house, "ok" if poll_ok == f"s{p['id']}" else "ko" if poll_ko == f"s{p['id']}" else "") for p in polls)
    og = f'<meta property="og:title" content="{escape(event["title"])}"><meta property="og:description" content="{escape(when(event) or "Invitation")}">'
    return _document(event["title"], event["theme"], css, head + asks + form + (_share(share) if share else ""), og)


def mail(event, house, kind, link, questions=()):
    """Renvoie (objet, texte, html)."""
    remind, poll = kind == "rappel", kind == "sondage"
    subject = f"{'Rappel : ' if remind else 'Votre avis : ' if poll else 'Invitation : '}{event['title']}"
    until = f" avant le {long_day(event['deadline'])}" if event["deadline"] else ""
    intro = ("Nous n'avons pas encore votre réponse, et elle nous aide à tout préparer." if remind else event["message"]) or "Vous avez une invitation !"
    ask = f"Merci de nous dire{until} si vous serez là :"
    if poll:
        intro = "Nous préparons la fête et nous aimerions votre avis :\n" + "\n".join(questions)
        ask = "Quelques secondes suffisent pour voter :"
    end = f"Une question ? {event['contact']}" if event["contact"] else ""
    facts = [t for t in (when(event)[:1].upper() + when(event)[1:], event["place"]) if t]
    text = "\n\n".join(p for p in (f"Bonjour {house['name']},", intro, event["title"] + "".join("\n" + f for f in facts), f"{ask}\n{link}",
                                  end, event["host"], "Ce lien est personnel, merci de ne pas le transférer.") if p) + "\n"
    color = THEMES.get(event["theme"], THEMES["nuit"])
    para = lambda t, style="": f'<p style="margin:0 0 16px;{style}">{_lines(t)}</p>' if t else ""  # noqa: E731
    html = f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"></head><body style="margin:0;padding:24px 12px;background:#f3f3f6;font-family:Arial,sans-serif;font-size:16px;line-height:1.5;color:#20212b">
<div style="max-width:560px;margin:0 auto;background:#fff;border-radius:12px;overflow:hidden"><div style="background:{color};color:#fff;padding:26px 28px;font-size:24px;font-weight:bold">{escape(event["title"])}</div>
<div style="padding:26px 28px">{para(f"Bonjour {house['name']},")}{para(intro)}{para(chr(10).join(facts), "font-weight:bold")}{para(ask)}
<p style="margin:0 0 20px"><a href="{escape(link)}" style="display:inline-block;background:{color};color:#fff;text-decoration:none;font-weight:bold;padding:13px 22px;border-radius:8px">{"Donner mon avis" if poll else "Voir l'invitation et répondre"}</a></p>
{para(end)}{para(event["host"])}<p style="margin:0;color:#62647a;font-size:13px">Ce lien est personnel, merci de ne pas le transférer.</p></div></div></body></html>"""
    return subject, text, html


def short(event, house, kind, link):
    """Message court, pour un SMS ou une messagerie."""
    date_ = when(event)
    if kind == "invitation" and event["sms_text"]:
        words = {"nom": house["name"], "fete": event["title"], "date": date_, "lien": link}
        return re.sub(r"\{(nom|fete|date|lien)\}", lambda m: words[m[1]], event["sms_text"])
    party = event["title"] + (f", {date_}" if date_ else "")
    until = f" avant le {long_day(event['deadline'])}" if event["deadline"] else ""
    return f"Bonjour {house['name']}, " + {
        "invitation": f"voici votre invitation : {party}. Dites-nous{until} si vous serez là : {link}",
        "rappel": f"nous n'avons pas encore votre réponse pour {party}. Merci de nous dire{until} si vous serez là : {link}",
        "sondage": f"nous préparons {event['title']} et nous aimerions votre avis. Votez ici : {link}"}[kind]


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
    start = datetime.fromisoformat(f"{event['day']}T{event['start']}")
    if event["stop"]:
        stop = datetime.fromisoformat(f"{event['day']}T{event['stop']}")
        stop += timedelta(days=stop <= start)  # une fête qui finit après minuit
    else:
        stop = start + timedelta(hours=4)
    utc = lambda d: d.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # noqa: E731  (heure locale du serveur, variable TZ)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Nidobyte//NidoFete//FR", "BEGIN:VEVENT", f"UID:fete-{event['id']}-{house['id']}-{int(event['created'])}@nidofete",
             f"DTSTAMP:{utc(datetime.now())}", f"DTSTART:{utc(start)}", f"DTEND:{utc(stop)}", f"SUMMARY:{_ics(event['title'])}"]
    if event["place"]:
        lines.append(f"LOCATION:{_ics(event['place'])}")
    return "\r\n".join(map(_fold, lines + ["END:VEVENT", "END:VCALENDAR"])) + "\r\n"
