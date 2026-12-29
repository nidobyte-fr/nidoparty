"""Serveur des invités, le seul à exposer sur Internet : une page par lien personnel, rien d'autre."""

from __future__ import annotations

import re
import time
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as HttpError

from . import ctx, pages, polls, sharing, texts

WEB = Path(__file__).parent / "web"
MAX_BODY = 32_768  # octets, bien au-dessus d'une réponse complète
MAX_POSTS = 20  # réponses par lien et par heure
HEADERS = {
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex, nofollow", "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"}

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
_posts: dict[int, list[float]] = {}


@app.middleware("http")
async def headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(HEADERS)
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


def _find(token):
    house = ctx.store.one("SELECT * FROM households WHERE token=?", token) if re.fullmatch(r"[\w-]{20,60}", token, re.A) else None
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
def style():
    return FileResponse(WEB / "style.css", media_type="text/css")


@app.get("/i/{token}")
def show(request: Request, token: str, ok: str = "", ko: str = "", lang: str = ""):
    house, event = _find(token)
    if lang in texts.LANGS:
        response = RedirectResponse(token, 303)  # adresse relative, sans le paramètre
        response.set_cookie("lang", lang, max_age=31_536_000, httponly=True, samesite="lax")
        return response
    return HTMLResponse(_page(event, house, _lang(request, event["lang"]), saved=ok == "1" and bool(house["answer"]), poll_ok=ok, poll_ko=ko))


def _page(event, house, lang, **more):
    share = sharing.for_household(sharing.load(ctx.store, event["id"]), house["id"]) if event["show_shares"] else None
    return pages.invitation(event, house, closed=ctx.is_closed(event), polls=polls.load(ctx.store, event["id"], open_only=True), share=share, lang=lang, switch=True, **more)


@app.get("/i/{token}/fete.ics")
def calendar(token: str):
    house, event = _find(token)
    if not (event["day"] and event["start"]):
        raise HTTPException(404)
    return Response(pages.ics(event, house), media_type="text/calendar", headers={"Content-Disposition": 'attachment; filename="fete.ics"'})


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


def _form(house, raw):
    """Champs du formulaire, après contrôle du nombre d'envois de ce foyer."""
    recent = [t for t in _posts.get(house["id"], []) if time.time() - t < 3600]
    if len(recent) >= MAX_POSTS:
        raise HTTPException(429)
    _posts[house["id"]] = recent + [time.time()]
    try:
        return parse_qs(raw.decode(), max_num_fields=30)
    except ValueError:
        raise HTTPException(400) from None


def _vote(token, poll, raw):
    house, event = _find(token)
    if not re.fullmatch(r"\d{1,9}", poll, re.A):
        raise HTTPException(404)
    if ctx.is_closed(event):
        raise HTTPException(403)
    known, chosen = {p["id"] for p in polls.load(ctx.store, event["id"], open_only=True)}, _form(house, raw).get("choix", [])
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
    form = {k: v[0].replace("\x00", "").replace("\r\n", "\n").strip() for k, v in _form(house, raw).items()}
    reply, counts = form.get("answer", ""), [form.get(k, "0") for k in ("adults", "children")]
    error = ""
    if reply not in pages.ANSWERS:
        error = "Choisissez une réponse : oui, peut-être ou non."
    elif reply != "non":
        if not all(re.fullmatch(r"\d{1,2}", c, re.A) and int(c) <= 50 for c in counts):
            error = "Indiquez le nombre d'adultes et d'enfants, entre 0 et 50."
        elif not any(map(int, counts)):
            error = "Indiquez au moins une personne, ou répondez non."
    diet, comment = form.get("diet", "")[:500], form.get("comment", "")[:1000]
    if error:
        values = {"answer": reply, "adults": counts[0][:3], "children": counts[1][:3], "diet": diet, "comment": comment}
        page = _page(event, house, lang, error=error, values={k: pages.escape(v) if k in ("adults", "children") else v for k, v in values.items()})
        return HTMLResponse(page, 400)
    adults, children = (0, 0) if reply == "non" else map(int, counts)
    ctx.store.update("households", house["id"], answer=reply, r_adults=adults, r_children=children, diet=diet, comment=comment, answered=time.time(),
                     answered_by="invite")
    ctx.alerts.add(house["id"])
    return RedirectResponse(f"{token}?ok=1#reponse", 303)  # adresse relative : marche aussi derrière un sous-chemin
