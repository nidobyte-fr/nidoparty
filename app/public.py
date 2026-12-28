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

from . import ctx, pages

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
    texts = {404: ("Page introuvable", "Ce lien d'invitation n'existe pas ou n'est plus valable. Vérifiez qu'il est complet, ou demandez-en un nouveau à la personne qui vous invite."),
             429: ("Un instant", "Trop de modifications en peu de temps. Réessayez dans une heure.")}
    title, text = texts.get(err.status_code, ("Demande refusée", "Cette demande n'a pas pu être traitée."))
    depth = min(request.url.path.count("/") - 1, 10)
    return HTMLResponse(pages.notice(title, text, "../" * depth + "style.css"), err.status_code)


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
def show(token: str, ok: str = ""):
    house, event = _find(token)
    return HTMLResponse(pages.invitation(event, house, closed=ctx.is_closed(event), saved=ok == "1" and bool(house["answer"])))


@app.get("/i/{token}/fete.ics")
def calendar(token: str):
    house, event = _find(token)
    if not (event["day"] and event["start"]):
        raise HTTPException(404)
    return Response(pages.ics(event, house), media_type="text/calendar", headers={"Content-Disposition": 'attachment; filename="fete.ics"'})


@app.post("/i/{token}")
async def answer(token: str, request: Request):
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY:
            raise HTTPException(413)
    return await run_in_threadpool(_answer, token, raw)


def _answer(token, raw):
    house, event = _find(token)
    if ctx.is_closed(event):
        return HTMLResponse(pages.invitation(event, house, closed=True), 403)
    recent = [t for t in _posts.get(house["id"], []) if time.time() - t < 3600]
    if len(recent) >= MAX_POSTS:
        raise HTTPException(429)
    _posts[house["id"]] = recent + [time.time()]
    try:
        form = {k: v[0].replace("\x00", "").replace("\r\n", "\n").strip() for k, v in parse_qs(raw.decode(), max_num_fields=20).items()}
    except ValueError:
        raise HTTPException(400) from None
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
        page = pages.invitation(event, house, error=error, values={k: pages.escape(v) if k in ("adults", "children") else v for k, v in values.items()})
        return HTMLResponse(page, 400)
    adults, children = (0, 0) if reply == "non" else map(int, counts)
    ctx.store.update("households", house["id"], answer=reply, r_adults=adults, r_children=children, diet=diet, comment=comment, answered=time.time(),
                     answered_by="invite")
    return RedirectResponse(f"{token}?ok=1#reponse", 303)  # adresse relative : marche aussi derrière un sous-chemin
