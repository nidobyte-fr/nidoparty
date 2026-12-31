"""Serveur des invités, le seul à exposer sur Internet : les pages des liens personnels et du lien commun, rien d'autre."""

from __future__ import annotations

import re
import secrets
import time
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as HttpError

from . import checks, ctx, guests, links, mailer, pages, phones, polls, qr, sharing, texts

WEB = Path(__file__).parent / "web"
MAX_BODY = 32_768  # octets, bien au-dessus d'une réponse complète
MAX_POSTS = 20  # réponses par lien et par heure
MAX_JOINS = 60  # inscriptions par fête et par heure
MAX_PENDING = 200  # inscriptions à valider par fête
MAX_HOUSES = 1000  # foyers par fête, au-delà desquels personne ne s'inscrit plus seul
MAX_MAILS = 30  # mails de confirmation par jour, toutes fêtes confondues : le formulaire est public
MAX_TEXTS = 20  # de même pour les SMS, en plus des limites de texter.py
ICONS = {"icon.svg", "icon-180.png", "icon-192.png"}
LOOKS = {"jour": "not all", "nuit": "all"}
HEADERS = {
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex, nofollow", "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"}

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
_posts: dict[int, list[float]] = {}
_joins: dict[int, list[float]] = {}
_once: dict[str, tuple[int, str, str]] = {}  # formulaires déjà envoyés : (fête, nom, lien créé)


@app.middleware("http")
async def headers(request: Request, call_next):
    response = await call_next(request)
    kept = response.headers.get("cache-control")  # seules les images en fixent un
    response.headers.update(HEADERS | ({"Cache-Control": kept} if kept else {}))
    return response


@app.exception_handler(HttpError)
async def http_error(request, err):
    known = {404: ("Page introuvable", "Ce lien d'invitation n'existe pas ou n'est plus valable. Vérifiez qu'il est complet, ou demandez-en un nouveau à la personne qui vous invite."),
             429: ("Un instant", "Trop de modifications en peu de temps. Réessayez dans une heure.")}
    title, text = known.get(err.status_code, ("Demande refusée", "Cette demande n'a pas pu être traitée."))
    depth = min(request.url.path.count("/") - 1, 10)
    return HTMLResponse(pages.notice(title, text, "../" * depth + "style.css", _lang(request, "fr")), err.status_code)


def _lang(request, default):
    """Langue choisie par l'invité, sinon celle de son appareil, sinon celle de la fête."""
    chosen = request.cookies.get("lang", "")
    return chosen if chosen in texts.LANGS else texts.preferred(request.headers.get("accept-language", ""), default)


TOKEN = re.compile(r"[\w-]{20,60}", re.A)


def _find(token):
    house = None
    if TOKEN.fullmatch(token):
        house = ctx.store.one("SELECT * FROM households WHERE token=?", token) or ctx.store.one(
            "SELECT h.* FROM households h JOIN aliases a ON a.household_id=h.id WHERE a.token=?", token)
    if not house:
        raise HTTPException(404)
    return house, ctx.store.one("SELECT * FROM events WHERE id=?", house["event_id"])


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/robots.txt")
def robots():
    return Response("User-agent: *\nDisallow: /\n", media_type="text/plain")


@app.get("/style.css")
def style(request: Request):
    """Le mode jour ou nuit choisi par l'invité remplace celui de son appareil, sur toutes les pages et sans script."""
    forced = LOOKS.get(request.cookies.get("mode", ""))
    css = (WEB / "style.css").read_text(encoding="utf-8")
    return Response(css.replace("@media (prefers-color-scheme:dark)", f"@media {forced}") if forced else css, media_type="text/css")


@app.get("/icon{rest}")
def icon(rest: str):
    if f"icon{rest}" not in ICONS:
        raise HTTPException(404)
    return FileResponse(WEB / f"icon{rest}", headers={"Cache-Control": "public, max-age=86400"})


def _choose(token, lang, mode):
    """Retient la langue ou le mode demandé par un lien en haut de la page."""
    name, value = ("lang", lang) if lang in texts.LANGS else ("mode", mode)
    if name == "mode" and mode not in LOOKS:
        return None
    response = RedirectResponse(token, 303)  # adresse relative, sans le paramètre
    response.set_cookie(name, value, max_age=31_536_000, httponly=True, samesite="lax")
    return response


@app.get("/i/{token}")
def show(request: Request, token: str, ok: str = "", ko: str = "", lang: str = "", mode: str = "", inscrit: str = ""):
    house, event = _find(token)
    if chosen := _choose(token, lang, mode):
        return chosen
    return HTMLResponse(_page(event, house, _lang(request, event["lang"]), saved=ok == "1" and bool(house["answer"]), poll_ok=ok, poll_ko=ko, fresh=inscrit == "1"))


def _photo(token, event):
    """Adresse de l'image, relative à la page. L'empreinte change avec l'image, pour ne pas garder l'ancienne en mémoire."""
    return f"{token}/photo.jpg?v={event['picture']}" if event["picture"] else ""


def _site(part):
    """Début d'adresse complet : l'aperçu d'un lien partagé en a besoin pour montrer l'image."""
    url = ctx.store.settings()["public_url"]
    return f"{url}/{part}/" if url else ""


def _picture(event):
    found = ctx.store.one("SELECT data FROM pictures WHERE event_id=?", event["id"])
    if not found:
        raise HTTPException(404)
    return Response(found["data"], media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@app.get("/i/{token}/photo.jpg")
def photo(token: str):
    return _picture(_find(token)[1])


@app.get("/e/{token}/photo.jpg")
def join_photo(token: str):
    return _picture(_party(token))


def _hidden(event, house):
    """Le lieu attend la validation, sauf si l'organisateur le montre à tous."""
    return bool(house["pending"]) and not event["join_place"]


def _polls(event, house):
    votes = polls.load(ctx.store, event["id"], open_only=True, house_id=house["id"])
    return [p for p in votes if house["id"] in p["for"] and (p["kind"] != "lieu" or not _hidden(event, house))]


def _open_polls(event):
    """Sondages qui s'adressent à une personne pas encore inscrite."""
    return [p for p in polls.load(ctx.store, event["id"], open_only=True) if polls.concerns(p)]


def _page(event, house, lang, fresh=False, **more):
    share = sharing.for_household(sharing.load(ctx.store, event["id"]), house["id"]) if _shows(event) else None
    settings = ctx.store.settings()
    return pages.invitation(event, house, closed=ctx.is_closed(event), polls=_polls(event, house), share=share, lang=lang, switch=True,
                            link=mailer.link(settings, house), sending=_sending(house) if fresh or house["pending"] else None, fresh=fresh,
                            photo=_photo(house["token"], event), site=_site("i"), **more)


@app.get("/i/{token}/fete.ics")
def calendar(token: str):
    house, event = _find(token)
    if not event["day"]:
        raise HTTPException(404)
    return Response(pages.ics(event | ({"place": ""} if _hidden(event, house) else {}), house), media_type="text/calendar", headers={"Content-Disposition": 'attachment; filename="fete.ics"'})


@app.get("/i/{token}/qr.png")
def code(token: str):
    link = mailer.link(ctx.store.settings(), _find(token)[0])
    if not link:
        raise HTTPException(404)
    return Response(qr.png(link), media_type="image/png")


async def _body(request):
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY:
            raise HTTPException(413)
    return raw


@app.post("/i/{token}")
async def answer(token: str, request: Request):
    return await run_in_threadpool(_answer, token, await _body(request), request)


@app.post("/i/{token}/sondage/{poll}")
async def vote(token: str, poll: str, request: Request):
    return await run_in_threadpool(_vote, token, poll, await _body(request))


@app.post("/i/{token}/paiement/{to}")
async def pay(token: str, to: str, request: Request):
    return await run_in_threadpool(_pay, token, to, await _body(request))


def _shows(event):
    """Le partage des frais sert pour cette fête, et ses participants le voient."""
    return bool(event["sharing"] and event["show_shares"])


def _pay(token, to, raw):
    """L'invité annonce avoir remboursé quelqu'un : la somme exacte qu'il lui doit, rien d'autre. L'organisateur vérifie ensuite."""
    house, event = _find(token)
    if not _shows(event):
        raise HTTPException(404)
    amount = _form(house, raw).get("montant", [""])[0]
    with ctx.store.tx():  # un second appui ne trouve plus rien à payer
        share = sharing.for_household(sharing.load(ctx.store, event["id"]), house["id"])
        if any(m["out"] and (str(m["id"]), str(m["amount"])) == (to, amount) for m in (share or {"moves": ()})["moves"]):
            row = ctx.store.insert("expenses", event_id=event["id"], kind="remboursement", label="Remboursement", amount=int(amount), day=date.today().isoformat(),
                                   payer_id=share["id"], declared=1)
            ctx.store.insert("expense_for", expense_id=row, sharer_id=int(to))
    return RedirectResponse(f"../../{token}#frais", 303)


@app.post("/i/{token}/remboursement")
async def refund(token: str, request: Request):
    return await run_in_threadpool(_refund, token, await _body(request))


def _refund(token, raw):
    """L'invité qui a avancé de l'argent dit comment le lui rendre."""
    house, event = _find(token)
    share = sharing.for_household(sharing.load(ctx.store, event["id"]), house["id"]) if _shows(event) else None
    if not share or not share["lent"]:
        raise HTTPException(404)
    form = _form(house, raw)
    to, pal, url = (" ".join(form.get(k, [""])[0].replace("\x00", "").split()) for k in ("wero", "paypal", "lien"))
    url = links.complete(url)
    if url and "://" not in url:
        url = f"https://{url}"
    pal = sharing.paypal(pal)
    good = len(to) <= 200 and pal is not None and len(url) <= 500 and re.fullmatch(sharing.PAY_URL, url)
    if good:
        me = ctx.store.one("SELECT host FROM sharers WHERE id=?", share["id"])
        ctx.store.update(*(("events", event["id"]) if me["host"] else ("sharers", share["id"])), **sharing.ways(to, pal, url))
    return RedirectResponse(f"../{token}?{'ok' if good else 'ko'}=lien#frais", 303)


def _form(house, raw):
    """Champs du formulaire, après contrôle du nombre d'envois de ce foyer."""
    recent = [t for t in _posts.get(house["id"], []) if time.time() - t < 3600]
    if len(recent) >= MAX_POSTS:
        raise HTTPException(429)
    _posts[house["id"]] = recent + [time.time()]
    return _fields(raw)


def _fields(raw):
    try:
        return parse_qs(raw.decode(), max_num_fields=40)
    except ValueError:
        raise HTTPException(400) from None


def _vote(token, poll, raw):
    house, event = _find(token)
    if not re.fullmatch(r"\d{1,9}", poll, re.A):
        raise HTTPException(404)
    if ctx.is_closed(event):
        raise HTTPException(403)
    known, chosen = {p["id"] for p in _polls(event, house)}, _form(house, raw).get("choix", [])
    good = int(poll) in known and bool(chosen) and all(re.fullmatch(r"\d{1,9}", c, re.A) for c in chosen)
    if good:  # 0 : aucun ne convient, à cocher seul
        ids = {int(c) for c in chosen}
        good = polls.vote(ctx.store, int(poll), house["id"], ids - {0}) if ids == {0} or 0 not in ids else False
    return RedirectResponse(f"../../{token}?{'ok' if good else 'ko'}=s{poll}#{f'sondage-{poll}' if int(poll) in known else ''}", 303)


def _answer(token, raw, request):
    house, event = _find(token)
    lang = _lang(request, event["lang"])
    if ctx.is_closed(event):
        return HTMLResponse(_page(event, house, lang), 403)
    values, error = _check(_form(house, raw))
    if error:
        return HTMLResponse(_page(event, house, lang, error=error, values=values), 400)
    _save(house["id"], values)
    return RedirectResponse(f"{token}?ok=1#reponse", 303)  # adresse relative : marche aussi derrière un sous-chemin


def _check(fields):
    """Réponse du formulaire et message d'erreur éventuel."""
    form = {k: v[0].replace("\x00", "").replace("\r\n", "\n").strip() for k, v in fields.items()}
    reply, counts = form.get("answer", ""), [form.get(k, "0") for k in ("adults", "children")]
    error = ""
    if reply not in pages.ANSWERS:
        error = "Choisissez une réponse : oui, peut-être ou non."
    elif reply != "non":
        if not all(re.fullmatch(r"\d{1,2}", c, re.A) and int(c) <= 50 for c in counts):
            error = "Indiquez le nombre d'adultes et d'enfants, entre 0 et 50."
        elif not any(map(int, counts)):
            error = "Indiquez au moins une personne, ou répondez non."
    values = {"answer": reply, "adults": counts[0][:3], "children": counts[1][:3], "diet": pages.join_diets(fields.get("regime", []), form.get("diet", "")), "comment": form.get("comment", "")[:1000]}
    if error:  # ces deux champs sont repris tels quels dans la page
        values |= {k: pages.escape(values[k]) for k in ("adults", "children")}
    return values, error


def _save(house_id, values):
    adults, children = (0, 0) if values["answer"] == "non" else (int(values["adults"]), int(values["children"]))
    ctx.store.update("households", house_id, answer=values["answer"], r_adults=adults, r_children=children, diet=values["diet"], comment=values["comment"],
                     answered=time.time(), answered_by="invite")
    ctx.alerts.add(house_id)


# --- Lien commun --------------------------------------------------------------
def _party(token):
    event = ctx.store.one("SELECT * FROM events WHERE join_token=? AND join_open=1", token) if TOKEN.fullmatch(token) else None
    if not event:
        raise HTTPException(404)
    return event


def _join_page(request, event, status=200, **more):
    known = request.cookies.get(f"fete{event['id']}", "")
    try:
        known = known if known and _find(known)[1]["id"] == event["id"] else ""
    except HTTPException:
        known = ""
    return HTMLResponse(pages.join(event, _lang(request, event["lang"]), closed=ctx.is_closed(event), polls=_open_polls(event), known=known,
                                   once=secrets.token_urlsafe(18), photo=_photo(event["join_token"], event), site=_site("e"), **more), status)


@app.get("/e/{token}")
def join_page(request: Request, token: str, lang: str = "", mode: str = ""):
    event = _party(token)
    return _choose(token, lang, mode) or _join_page(request, event)


@app.post("/e/{token}")
async def join(token: str, request: Request):
    return await run_in_threadpool(_join, token, await _body(request), request)


def _join(token, raw, request):
    event = _party(token)
    if ctx.is_closed(event):
        return _join_page(request, event, 403)
    fields = _fields(raw)
    one = lambda key, size: " ".join(fields.get(key, [""])[0].replace("\x00", "").split())[:size]  # noqa: E731
    name, reach, once = one("name", 120), one("reach", 200), one("once", 60)
    first = pages.asks_date_first(event, _open_polls(event))
    values, error = ({}, "") if first else _check(fields)
    if not name:
        error = "Indiquez votre nom."
    elif event["join_reach"] and not guests.EMAIL.match(reach) and not phones.NUMBER.search(reach):
        error = "Indiquez un numéro de téléphone ou une adresse mail valide."
    if error:
        return _join_page(request, event, 400, error=error, values=values | {"name": name, "reach": reach})
    with ctx.store.lock:  # un double appui sur le bouton n'inscrit pas deux fois
        sent = _once.get(once)
        if sent and sent[:2] == (event["id"], name):
            return _welcome(event, sent[2], not first)
        recent = [t for t in _joins.get(event["id"], []) if time.time() - t < 3600]
        houses = ctx.store.rows("SELECT id, name, email, phone, pending FROM households WHERE event_id=?", event["id"])
        if len(recent) >= MAX_JOINS or sum(h["pending"] for h in houses) >= MAX_PENDING or len(houses) >= MAX_HOUSES:
            raise HTTPException(429)
        mail = bool(guests.EMAIL.match(reach))
        who = {"name": name, "email": reach if mail else "", "phone": "" if mail else reach[:40]}
        # Sans validation, une personne déjà dans la liste attend quand même : son foyer serait compté deux fois.
        wait = event["join_check"] or guests.match(who, houses, ctx.store.settings()["phone_prefix"]) is not None
        size = {"adults": int(values["adults"]), "children": int(values["children"])} if values.get("answer") in ("oui", "peutetre") else {}
        house_id = ctx.store.add_household(event["id"], pending=int(wait), **who, **size)
        if values:
            _save(house_id, values)
        personal = ctx.store.one("SELECT token FROM households WHERE id=?", house_id)["token"]
        if "inscription" not in event["silent"].split():
            _confirm(house_id, mail, reach)
        _joins[event["id"]] = recent + [time.time()]
        if TOKEN.fullmatch(once):
            _once[once] = (event["id"], name, personal)
            while len(_once) > 500:
                del _once[next(iter(_once))]
    return _welcome(event, personal, not first)


def _confirm(house_id, mail, reach):
    """Envoie son lien à la personne inscrite, si l'envoi a été vérifié : un message par destinataire et par jour, et un plafond en tout."""
    settings, now = ctx.store.settings(), time.time()
    number = phones.normalize(reach, settings["phone_prefix"])
    if not checks.working(ctx.store, "mail" if mail else "sms") or not mail and not number.startswith(settings["phone_prefix"]):
        return
    if not mail and ctx.texter.limit(settings, number, 1):
        return
    recent = ctx.store.rows("SELECT m.channel, h.email, h.phone FROM mails m JOIN households h ON h.id=m.household_id WHERE m.kind='inscription' AND m.created>?", now - 86400)
    known = [r["email"].casefold() if mail else phones.normalize(r["phone"], settings["phone_prefix"]) for r in recent if (r["channel"] == "mail") == mail]
    if len(known) >= (MAX_MAILS if mail else MAX_TEXTS) or (reach.casefold() if mail else number) in known:
        return
    ctx.store.insert("mails", household_id=house_id, kind="inscription", channel="mail" if mail else "sms", status="attente", created=now, updated=now)
    (ctx.mailer if mail else ctx.texter).wake.set()


def _sending(house):
    """Envoi du lien personnel : (canal, déjà parti), ou rien s'il a échoué ou n'aura pas lieu."""
    row = ctx.store.one("SELECT channel, status FROM mails WHERE household_id=? AND kind='inscription' ORDER BY id DESC", house["id"])
    if not row or row["status"] == "erreur" or row["status"] != "envoye" and not checks.working(ctx.store, row["channel"]):
        return None
    return row["channel"], row["status"] == "envoye"


def _welcome(event, personal, answered):
    response = RedirectResponse(f"../i/{personal}?inscrit=1" + ("&ok=1" if answered else "") + "#inscription", 303)
    response.set_cookie(f"fete{event['id']}", personal, max_age=31_536_000, httponly=True, samesite="lax")
    return response
