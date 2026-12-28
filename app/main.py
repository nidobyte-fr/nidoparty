"""Serveur de l'organisateur : API JSON et page unique, jamais exposé aux invités."""

from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
import time
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from . import NAME, VERSION, ctx, guests, mailer, pages
from .store import new_token

WEB = Path(__file__).parent / "web"
INGRESS_PEER = "172.30.32.2"
ADDON = bool(os.environ.get("SUPERVISOR_TOKEN"))
PASSWORD = os.environ.get("NIDOFETE_PASSWORD", "")
MAX_CSV = 1_000_000
REMIND_GAP = 3 * 86400  # pas deux rappels au même foyer en moins de trois jours

app = FastAPI(title=NAME, version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
_failures: list[float] = []


def _cookie() -> str:
    return hmac.new(bytes.fromhex(ctx.store.get("cookie_key")), hashlib.sha256(PASSWORD.encode()).digest(), hashlib.sha256).hexdigest()


def _allowed(request: Request) -> bool:
    if ADDON:  # seul le proxy Ingress, déjà authentifié par Home Assistant, est accepté
        return bool(request.client) and request.client.host == INGRESS_PEER
    return bool(PASSWORD) and hmac.compare_digest(request.cookies.get("nidofete", "").encode(), _cookie().encode())


@app.middleware("http")
async def guard(request: Request, call_next):
    public = not ADDON and request.url.path in ("/", "/api/login", "/api/health", "/api/style.css")
    if not public and not _allowed(request):
        return JSONResponse({"detail": "Connexion nécessaire"}, 403 if ADDON else 401)
    # Un formulaire d'un autre site ne peut pas ajouter cet en-tête.
    if request.method != "GET" and request.headers.get("x-nidofete") != "1":
        return JSONResponse({"detail": "Requête refusée"}, 403)
    response = await call_next(request)
    response.headers.update({
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; "
                                   "img-src 'self' data:; frame-src 'self'; base-uri 'none'; form-action 'none'"})
    if not ADDON:
        response.headers["X-Frame-Options"] = "SAMEORIGIN"  # l'aperçu de l'invitation s'affiche dans la page
    return response


@app.get("/")
def index():
    return FileResponse(WEB / "index.html", media_type="text/html")


@app.get("/api/style.css")
def style():
    return FileResponse(WEB / "style.css", media_type="text/css")


@app.get("/api/health")
def health():
    return {"ok": True, "version": VERSION}


class Login(BaseModel):
    password: str = Field(max_length=500)


@app.post("/api/login")
def login(body: Login, request: Request, response: Response):
    if ADDON:
        return {"ok": True}
    _failures[:] = [t for t in _failures if time.time() - t < 300]
    if len(_failures) >= 10:
        raise HTTPException(429, "Trop d'essais, réessayez dans quelques minutes")
    if not PASSWORD:
        raise HTTPException(403, "Aucun mot de passe défini sur le serveur (NIDOFETE_PASSWORD)")
    if not hmac.compare_digest(body.password.encode(), PASSWORD.encode()):
        _failures.append(time.time())
        raise HTTPException(401, "Mot de passe incorrect")
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie("nidofete", _cookie(), httponly=True, samesite="strict", secure=secure, max_age=90 * 86400)
    return {"ok": True}


# --- Modèles ------------------------------------------------------------------
def _day(value):
    if value:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise ValueError("date non valable") from None
    return value


def _email(value):
    if value and not guests.EMAIL.match(value):
        raise ValueError("adresse mail non valable")
    return value


def text(size, least=0):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=least, max_length=size)]


Day = Annotated[str, AfterValidator(_day)]
Clock = Annotated[str, StringConstraints(pattern=r"^(([01]\d|2[0-3]):[0-5]\d)?$")]
Email = Annotated[text(200), AfterValidator(_email)]
Count = Annotated[int, Field(ge=0, le=50)]
Cents = Annotated[int, Field(ge=0, le=100_000_000)]
Answer = Literal["", "oui", "peutetre", "non"]


class Event(BaseModel):
    title: text(120, 1)
    day: Day = ""
    start: Clock = ""
    stop: Clock = ""
    place: text(500) = ""
    host: text(120) = ""
    contact: text(300) = ""
    message: text(3000) = ""
    deadline: Day = ""
    close_after: bool = False
    theme: Literal["nuit", "jardin", "corail", "prune"] = "nuit"
    budget: Cents = 0


class Household(BaseModel):
    name: text(120, 1)
    grp: text(60) = ""
    adults: Count = 1
    children: Count = 0
    email: Email = ""
    phone: text(40) = ""
    notes: text(1000) = ""
    invite: Literal["oui", "avoir"] = "oui"
    answer: Answer = ""
    r_adults: Count = 0
    r_children: Count = 0
    diet: text(500) = ""
    answered: float = 0  # réponse affichée à l'ouverture de la fiche


class Payment(BaseModel):
    label: text(100, 1)
    amount: Cents
    due: Day = ""
    paid: Day = ""


class Line(BaseModel):
    label: text(120, 1)
    provider: text(120) = ""
    contact: text(200) = ""
    status: Literal["idee", "devis", "reserve", "annule"] = "idee"
    amount: Cents = 0
    per_person: bool = False
    notes: text(1000) = ""
    payments: list[Payment] = Field([], max_length=20)


class Mails(BaseModel):
    kind: Literal["invitation", "rappel"]
    ids: list[int] = Field(min_length=1, max_length=2000)


class Settings(BaseModel):
    public_url: Annotated[text(200), StringConstraints(pattern=r"^(https?://[A-Za-z0-9.-]+(:\d{1,5})?(/[\w.~-]+)*/?)?$")] = ""
    smtp_host: Annotated[text(200), StringConstraints(pattern=r"^[A-Za-z0-9.-]*$")] = ""
    smtp_port: int = Field(587, ge=1, le=65535)
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_user: text(200) = ""
    smtp_password: str | None = Field(None, max_length=500)  # absent : inchangé
    from_name: text(120) = ""
    from_email: Email = ""


class Test(BaseModel):
    to: Annotated[Email, Field(min_length=3)]


# --- Lecture ------------------------------------------------------------------
def _event(event_id):
    event = ctx.store.one("SELECT * FROM events WHERE id=?", event_id)
    if not event:
        raise HTTPException(404, "Fête introuvable")
    return event


def _row(table, row_id):
    row = ctx.store.one(f"SELECT * FROM {table} WHERE id=?", row_id)
    if not row:
        raise HTTPException(404, "Élément introuvable, rechargez la page")
    return row


def _people(houses):
    """Personnes attendues : la réponse si elle est donnée, sinon l'estimation. Les réponses « non » ne comptent pas."""
    total = {"adults": 0, "children": 0, "yes": 0, "maybe": 0, "waiting": 0}
    for h in houses:
        adults, children = (h["r_adults"], h["r_children"]) if h["answer"] else (h["adults"], h["children"])
        total["adults"] += adults
        total["children"] += children
        total[{"oui": "yes", "peutetre": "maybe", "": "waiting"}.get(h["answer"], "yes")] += adults + children
    return total | {"expected": total["adults"] + total["children"]}


def _money(lines, people):
    total = {"planned": 0, "booked": 0, "paid": 0}
    for x in lines:
        x["total"] = x["amount"] * (people["expected"] if x["per_person"] else 1)
        x["paid"] = sum(p["amount"] for p in x["payments"] if p["paid"])
        total["paid"] += x["paid"]
        if x["status"] != "annule":
            total["planned"] += x["total"]
        if x["status"] == "reserve":
            total["booked"] += x["total"]
    return total


@app.get("/api/state")
def state():
    s = ctx.store.settings()
    has_password = bool(s.pop("smtp_password"))
    return {"name": NAME, "version": VERSION, "addon": ADDON, "events": ctx.store.rows("SELECT id, title, day FROM events ORDER BY day='', day DESC, id DESC"),
            "settings": s | {"has_password": has_password}, "mail_ready": mailer.ready(s) and bool(s["public_url"])}


@app.get("/api/events/{event_id}")
def show_event(event_id: int):
    event, settings = _event(event_id), ctx.store.settings()
    houses = ctx.store.rows("SELECT * FROM households WHERE event_id=?", event_id)
    last = {m["household_id"]: m for m in ctx.store.rows(
        "SELECT m.household_id, m.kind, m.status, m.message, m.next_try FROM mails m JOIN households h ON h.id=m.household_id WHERE h.event_id=? ORDER BY m.id", event_id)}
    for h in houses:
        h |= {"link": mailer.link(settings, h), "mail": last.get(h["id"])}
        del h["token"]
    houses.sort(key=lambda h: guests.norm(h["name"]))
    lines = ctx.store.rows("SELECT * FROM lines WHERE event_id=? ORDER BY id", event_id)
    pay = ctx.store.rows("SELECT p.* FROM payments p JOIN lines l ON l.id=p.line_id WHERE l.event_id=? ORDER BY p.due='', p.due, p.id", event_id)
    for x in lines:
        x["payments"] = [p for p in pay if p["line_id"] == x["id"]]
    people = _people(houses)
    return {"event": event | {"closed": ctx.is_closed(event), "when": pages.when(event)}, "households": houses, "lines": lines, "people": people,
            "money": _money(lines, people), "pending": sum(bool(h["mail"]) and h["mail"]["status"] in ("attente", "encours") for h in houses)}


# --- Fêtes --------------------------------------------------------------------
@app.post("/api/events")
def add_event(body: Event):
    return {"id": ctx.store.insert("events", **body.model_dump(), created=time.time())}


@app.put("/api/events/{event_id}")
def edit_event(event_id: int, body: Event):
    _event(event_id)
    ctx.store.update("events", event_id, **body.model_dump())
    return {"ok": True}


@app.delete("/api/events/{event_id}")
def delete_event(event_id: int):
    _event(event_id)
    ctx.store.run("DELETE FROM events WHERE id=?", event_id)
    return {"ok": True}


SAMPLE = {"id": 0, "token": "apercu", "name": "Famille Exemple", "adults": 2, "children": 1, "answer": "", "r_adults": 0, "r_children": 0, "diet": "", "comment": ""}


@app.get("/api/events/{event_id}/preview")
def preview(event_id: int, kind: Literal["page", "invitation", "rappel"] = "page"):
    event = _event(event_id)
    if kind == "page":
        return HTMLResponse(pages.invitation(event, SAMPLE, css="../../style.css"))
    _, _, html = pages.mail(event, SAMPLE, kind, "https://exemple.invalid/")
    return HTMLResponse(html)


# --- Invités ------------------------------------------------------------------
@app.post("/api/events/{event_id}/households")
def add_household(event_id: int, body: Household):
    _event(event_id)
    data = body.model_dump(exclude={"answered"})
    return {"id": ctx.store.add_household(event_id, **data, **_answered(data))}


def _answered(data):
    if data["answer"] == "non":
        data |= {"r_adults": 0, "r_children": 0}
    return {"answered": time.time() if data["answer"] else 0, "answered_by": "organisateur" if data["answer"] else ""}


@app.put("/api/households/{house_id}")
def edit_household(house_id: int, body: Household):
    with ctx.store.lock:
        old, data = _row("households", house_id), body.model_dump(exclude={"answered"})
        if old["answered"] != body.answered:
            raise HTTPException(409, "Cet invité vient de répondre : fermez la fiche et rouvrez-la")
        stamp = _answered(data) if any(data[k] != old[k] for k in ("answer", "r_adults", "r_children")) else {}
        ctx.store.update("households", house_id, **data, **stamp)
    return {"ok": True}


@app.delete("/api/households/{house_id}")
def delete_household(house_id: int):
    _row("households", house_id)
    ctx.store.run("DELETE FROM households WHERE id=?", house_id)
    return {"ok": True}


@app.post("/api/households/{house_id}/link")
def renew_link(house_id: int):
    """Nouveau lien : l'ancien cesse de marcher tout de suite."""
    _row("households", house_id)
    ctx.store.update("households", house_id, token=new_token())
    return {"ok": True}


@app.post("/api/events/{event_id}/import")
async def import_guests(event_id: int, request: Request, dry: bool = True):
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_CSV:
            raise HTTPException(413, "Fichier trop lourd : 1 Mo au plus")
    return await run_in_threadpool(_import, event_id, raw, dry)


def _import(event_id, raw, dry):
    _event(event_id)
    try:
        found, warnings = guests.parse(raw)
    except guests.ImportFailed as err:
        raise HTTPException(400, str(err)) from err
    with ctx.store.lock:
        known, new = {guests.norm(r["name"]) for r in ctx.store.rows("SELECT name FROM households WHERE event_id=?", event_id)}, []
        for h in found:
            key = guests.norm(h["name"])
            if key in known:
                warnings.append(f"{h['name']} : déjà dans la liste, non repris")
                continue
            known.add(key)
            came = h["answer"] in ("oui", "peutetre")
            new.append(h | {"r_adults": h["adults"] if came else 0, "r_children": h["children"] if came else 0})
        if not dry:
            ctx.store.run("BEGIN")
            try:
                for h in new:
                    ctx.store.add_household(event_id, **h, **_answered(h))
            except BaseException:
                ctx.store.run("ROLLBACK")
                raise
            ctx.store.run("COMMIT")
    return {"items": new, "warnings": warnings[:100], "added": 0 if dry else len(new)}


@app.get("/api/events/{event_id}/export.csv")
def export_guests(event_id: int):
    _event(event_id)
    settings = ctx.store.settings()
    houses = sorted(ctx.store.rows("SELECT * FROM households WHERE event_id=?", event_id), key=lambda h: guests.norm(h["name"]))
    return Response(guests.export(houses, lambda h: mailer.link(settings, h)), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="invites.csv"'})


# --- Mails --------------------------------------------------------------------
@app.post("/api/events/{event_id}/mails")
def send_mails(event_id: int, body: Mails):
    event, settings, now, added = _event(event_id), ctx.store.settings(), time.time(), 0
    if not mailer.ready(settings) or not settings["public_url"]:
        raise HTTPException(400, "Complétez d'abord l'adresse publique et l'envoi de mails dans les réglages")
    if ctx.is_closed(event):
        raise HTTPException(400, "Les réponses sont closes pour cette fête")
    with ctx.store.lock:
        for house_id in dict.fromkeys(body.ids):
            h = ctx.store.one("SELECT * FROM households WHERE id=? AND event_id=?", house_id, event_id)
            if not h or not h["email"] or (body.kind == "rappel" and (h["answer"] or now - max(h["invited"], h["reminded"]) < REMIND_GAP)):
                continue
            try:
                ctx.store.insert("mails", household_id=house_id, kind=body.kind, status="attente", created=now, updated=now)
                added += 1
            except sqlite3.IntegrityError:  # déjà un mail en route
                pass
    ctx.mailer.wake.set()
    return {"added": added, "skipped": len(set(body.ids)) - added}


@app.delete("/api/events/{event_id}/mails")
def cancel_mails(event_id: int):
    _event(event_id)
    n = ctx.store.run("DELETE FROM mails WHERE status='attente' AND household_id IN (SELECT id FROM households WHERE event_id=?)", event_id).rowcount
    return {"cancelled": n}


# --- Budget -------------------------------------------------------------------
def _save_line(event_id, body, line_id=None):
    data = body.model_dump(exclude={"payments"})
    with ctx.store.lock:
        ctx.store.run("BEGIN")
        try:
            if line_id:
                ctx.store.update("lines", line_id, **data)
                ctx.store.run("DELETE FROM payments WHERE line_id=?", line_id)
            else:
                line_id = ctx.store.insert("lines", event_id=event_id, created=time.time(), **data)
            for p in body.payments:
                ctx.store.insert("payments", line_id=line_id, **p.model_dump())
        except BaseException:
            ctx.store.run("ROLLBACK")
            raise
        ctx.store.run("COMMIT")
    return {"id": line_id}


@app.post("/api/events/{event_id}/lines")
def add_line(event_id: int, body: Line):
    _event(event_id)
    return _save_line(event_id, body)


@app.put("/api/lines/{line_id}")
def edit_line(line_id: int, body: Line):
    return _save_line(_row("lines", line_id)["event_id"], body, line_id)


@app.delete("/api/lines/{line_id}")
def delete_line(line_id: int):
    _row("lines", line_id)
    ctx.store.run("DELETE FROM lines WHERE id=?", line_id)
    return {"ok": True}


# --- Réglages -----------------------------------------------------------------
@app.put("/api/settings")
def save_settings(body: Settings):
    old, data = ctx.store.settings(), body.model_dump()
    data["public_url"] = data["public_url"].rstrip("/")
    if data["smtp_password"] is None:
        # Le mot de passe enregistré ne part jamais vers un autre serveur que le sien.
        if old["smtp_password"] and data["smtp_user"] and (data["smtp_host"], data["smtp_user"]) != (old["smtp_host"], old["smtp_user"]):
            raise HTTPException(400, "Le serveur ou l'identifiant a changé : ressaisissez le mot de passe")
        data["smtp_password"] = old["smtp_password"]
    if not data["smtp_user"]:
        data["smtp_password"] = ""
    if data["smtp_security"] == "none" and data["smtp_user"]:
        raise HTTPException(400, "Sans chiffrement, le mot de passe circulerait en clair : choisissez STARTTLS ou SSL/TLS")
    ctx.store.set("settings", data)
    return {"ok": True}


@app.post("/api/settings/test")
def test_mail(body: Test):
    settings = ctx.store.settings()
    if not mailer.ready(settings):
        raise HTTPException(400, "Renseignez le serveur de mail et l'adresse d'expédition")
    try:
        mailer.deliver(settings, mailer.build(settings, body.to, f"Essai de {NAME}", f"L'envoi de mails fonctionne.\n\n{NAME}\n"))
    except mailer.MailError as err:
        raise HTTPException(400, str(err)) from err
    return {"ok": True}
