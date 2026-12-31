"""Serveur de l'organisateur : API JSON et page unique, jamais exposé aux invités."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import time
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, StringConstraints, model_validator

from . import NAME, VERSION, alerts, checks, ctx, guests, links, lodging, mailer, pages, phones, picture, polls, qr, sharing, texter, transfer
from .store import KINDS, SECRETS, new_token

WEB = Path(__file__).parent / "web"
INGRESS_PEER = "172.30.32.2"
ADDON = bool(os.environ.get("SUPERVISOR_TOKEN"))
DEV = os.environ.get("NIDOBYTE_BRANCH") == "dev"  # l'image est la même sur dev et main : la configuration de dev annonce la branche
PASSWORD = os.environ.get("NIDOPARTY_PASSWORD", "")
ICONS = {p.name for p in WEB.glob("icon*")}
OPEN = {"/", "/api/login", "/api/health", "/api/style.css", "/api/texts.js", "/api/manifest.webmanifest"} | {f"/api/icon/{n}" for n in ICONS}
MAX_CSV = 1_000_000
REMIND_GAP = 3 * 86400  # pas deux rappels au même foyer en moins de trois jours

app = FastAPI(title=NAME, version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
_failures: list[float] = []


def _cookie() -> str:
    return hmac.new(bytes.fromhex(ctx.store.get("cookie_key")), hashlib.sha256(PASSWORD.encode()).digest(), hashlib.sha256).hexdigest()


def _ingress(request: Request) -> bool:
    """Requête du proxy Ingress, que Home Assistant a déjà authentifiée. En Docker, cette adresse ne prouve rien."""
    return ADDON and bool(request.client) and request.client.host == INGRESS_PEER


def _allowed(request: Request) -> bool:
    if _ingress(request):
        return True
    return bool(PASSWORD) and hmac.compare_digest(request.cookies.get("nidoparty", "").encode(), _cookie().encode())


@app.middleware("http")
async def guard(request: Request, call_next):
    public = request.url.path in OPEN
    if not public and not _allowed(request):
        return JSONResponse({"detail": "Connexion nécessaire"}, 401)
    # Un formulaire d'un autre site ne peut pas ajouter cet en-tête.
    if request.method != "GET" and request.headers.get("x-nidoparty") != "1":
        return JSONResponse({"detail": "Requête refusée"}, 403)
    response = await call_next(request)
    response.headers.update({
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; "
                                   "img-src 'self' data:; manifest-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'none'"})
    if not _ingress(request):
        response.headers["X-Frame-Options"] = "SAMEORIGIN"  # l'aperçu de l'invitation s'affiche dans la page
    return response


@app.get("/")
def index():
    return FileResponse(WEB / "index.html", media_type="text/html")


@app.get("/api/style.css")
def style():
    return FileResponse(WEB / "style.css", media_type="text/css")


@app.get("/api/texts.js")
def translations():
    return FileResponse(WEB / "texts.js", media_type="text/javascript")


@app.get("/api/manifest.webmanifest")
def manifest():
    return FileResponse(WEB / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/api/icon/{name}")
def icon(name: str):
    if name not in ICONS:
        raise HTTPException(404, "Élément introuvable, rechargez la page")
    return FileResponse(WEB / name)


@app.get("/api/health")
def health():
    return {"ok": True, "version": VERSION}


class Login(BaseModel):
    password: str = Field(max_length=500)


@app.post("/api/login")
def login(body: Login, request: Request, response: Response):
    if _ingress(request):
        return {"ok": True}
    _failures[:] = [t for t in _failures if time.time() - t < 300]
    if len(_failures) >= 10:
        raise HTTPException(429, "Trop d'essais, réessayez dans quelques minutes")
    if not PASSWORD:
        if ADDON:
            raise HTTPException(403, "Accès direct fermé : définissez l'option admin_password de l'add-on, ou ouvrez la page depuis Home Assistant")
        raise HTTPException(403, "Aucun mot de passe défini sur le serveur (NIDOPARTY_PASSWORD)")
    if not hmac.compare_digest(body.password.encode(), PASSWORD.encode()):
        _failures.append(time.time())
        raise HTTPException(401, "Mot de passe incorrect")
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie("nidoparty", _cookie(), httponly=True, samesite="strict", secure=secure, max_age=90 * 86400)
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


def _with_link(value):
    if value and "{lien}" not in value:
        raise ValueError("le message court doit contenir {lien}")
    return value


def _silent(value):
    if not set(value.split()) <= set(KINDS):
        raise ValueError("envoi inconnu")
    return " ".join(k for k in KINDS if k in value.split())


def _gites(value):
    number = lodging.gites(links.complete(value))
    if number is None:
        raise ValueError("lien Gîtes de France non reconnu")
    return number


def _paypal(value):
    name = sharing.paypal(value)
    if name is None:
        raise ValueError("nom PayPal.Me non reconnu")
    return name


def text(size, least=0):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=least, max_length=size)]


Day = Annotated[str, AfterValidator(_day)]
Clock = Annotated[str, StringConstraints(pattern=r"^(([01]\d|2[0-3]):[0-5]\d)?$")]
Email = Annotated[text(200), AfterValidator(_email)]
Count = Annotated[int, Field(ge=0, le=50)]
Cents = Annotated[int, Field(ge=0, le=100_000_000)]
Answer = Literal["", "oui", "peutetre", "non"]


URL = r"^(https?://[A-Za-z0-9.-]+(:\d{1,5})?(/[\w.~-]+)*/?)?$"


class Event(BaseModel):
    title: text(120, 1)
    day: Day = ""
    end_day: Day = ""
    start: Clock = ""
    stop: Clock = ""
    place: text(500) = ""
    host: text(120) = ""
    contact: text(300) = ""
    message: text(3000) = ""
    deadline: Day = ""
    close_after: bool = False
    theme: Literal["nuit", "jardin", "corail", "prune"] = "nuit"
    lang: Literal["fr", "en"] = "fr"
    budget: Cents = 0
    sharing: bool = False
    show_shares: bool = False  # aussi sur la page de chaque participant
    silent: Annotated[str, AfterValidator(_silent)] = ""
    lodging: bool = False
    lodging_join: bool = False
    lodging_town: text(100) = ""
    lodging_list: text(3000) = ""
    lodging_gites: Annotated[text(1000), AfterValidator(_gites)] = ""
    ask: text(150) = ""
    sms_text: Annotated[text(500), AfterValidator(_with_link)] = ""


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


class Join(BaseModel):
    open: bool
    show_place: bool = False
    check: bool = True
    reach: bool = False
    renew: bool = False


class Letter(BaseModel):
    kind: Literal["invitation", "rappel", "sondage"]
    text: text(1000, 1)


class Frame(BaseModel):
    """Place de l'image dans un bandeau de 3 sur 2, qu'elle couvre en entier."""
    x: float = Field(le=0.001, ge=-1000)
    y: float = Field(le=0.001, ge=-1000)
    w: float = Field(gt=0, le=1000)
    h: float = Field(gt=0, le=1000)

    @model_validator(mode="after")
    def covers(self):
        if self.x + self.w < 2.999 or self.y + self.h < 1.999:
            raise ValueError("l'image ne couvre pas le bandeau")
        return self


class Accept(BaseModel):
    into: int | None = None  # foyer déjà dans la liste, sinon l'inscription en devient un


class Quote(BaseModel):
    provider: text(120, 1)
    contact: text(200) = ""
    amount: Cents = 0
    per_person: bool = False
    notes: text(500) = ""
    chosen: bool = False


class Line(BaseModel):
    label: text(120, 1)
    provider: text(120) = ""
    contact: text(200) = ""
    status: Literal["idee", "devis", "reserve", "annule"] = "idee"
    amount: Cents = 0
    per_person: bool = False
    notes: text(1000) = ""
    quotes: list[Quote] = Field([], max_length=20)

    @model_validator(mode="after")
    def one_choice(self):
        """Le devis retenu fixe le prestataire et le prix de la prestation."""
        chosen = [q for q in self.quotes if q.chosen]
        if len(chosen) > 1:
            raise ValueError("un seul devis peut être retenu")
        for q in chosen:
            self.provider, self.contact, self.amount, self.per_person = q.provider, q.contact, q.amount, q.per_person
        return self


class Mails(BaseModel):
    kind: Literal["invitation", "rappel", "sondage"]
    channel: Literal["mail", "sms"] = "mail"
    ids: list[int] = Field(min_length=1, max_length=2000)


class Sent(BaseModel):
    kind: Literal["invitation", "rappel", "sondage"]
    channel: Literal["whatsapp", "telephone", "mail"]


class Option(BaseModel):
    id: int | None = None
    label: text(200, 1)


class Poll(BaseModel):
    question: text(200, 1)
    kind: Literal["date", "lieu", "autre"] = "autre"
    multiple: bool = True
    show_results: bool = False
    groups: list[text(60)] = Field([], max_length=100)
    options: list[Option] = Field(min_length=2, max_length=20)

    @model_validator(mode="after")
    def check(self):
        if self.kind == "date":
            for o in self.options:
                _day(o.label)
            self.options.sort(key=lambda o: o.label)
        if len({guests.norm(o.label) or o.label for o in self.options}) < len(self.options):
            raise ValueError("deux choix identiques")
        return self


class Closing(BaseModel):
    option_id: int | None = None  # choix retenu


class Sharer(BaseModel):
    name: text(120, 1)
    household_id: int | None = None
    parts: int = Field(1, ge=1, le=50)
    pay_to: text(200) = ""
    pay_pal: Annotated[text(200), AfterValidator(_paypal)] = ""
    pay_url: Annotated[text(500), BeforeValidator(links.complete), StringConstraints(pattern=sharing.PAY_URL)] = ""


class Who(BaseModel):
    """Un participant : un foyer invité, une personne déjà notée, ou un nouveau nom hors de la liste."""
    household_id: int | None = None
    sharer_id: int | None = None
    name: text(120) = ""


class Share(Who):
    parts: int = Field(0, ge=0, le=50)  # pour combien il compte ; 0, comme d'habitude


class Payee(Who):
    """L'organisateur parmi les participants, et comment le rembourser. Personne : il ne participe pas."""
    pay_to: text(200) = ""
    pay_pal: Annotated[text(200), AfterValidator(_paypal)] = ""
    pay_url: Annotated[text(500), BeforeValidator(links.complete), StringConstraints(pattern=sharing.PAY_URL)] = ""


class Expense(BaseModel):
    label: text(120, 1)
    kind: Literal["frais", "remboursement"] = "frais"
    amount: Annotated[Cents, Field(ge=1)]
    day: Day = ""
    due: Day = ""
    paid: bool = True
    payer_id: int | None = None
    gather: bool = False  # à payer : cette personne collecte d'abord les parts, au lieu d'avancer l'argent
    line_id: int | None = None  # prestation dont c'est un paiement
    shared_by: list[int] = Field([], max_length=500)  # vide : pas de partage
    # Autre façon de les désigner, par foyer ou par nom : ils deviennent participants à l'enregistrement.
    payer: Who | None = None
    shared: list[Share] = Field([], max_length=500)

    @model_validator(mode="after")
    def whole(self):
        self.gather = self.gather and not self.paid and self.kind == "frais"
        if self.kind == "remboursement":
            self.paid, self.line_id, self.due = True, None, ""
            if self.payer_id is None or len(set(self.shared_by)) != 1 or self.payer_id in self.shared_by:
                raise ValueError("un remboursement va d'une personne à une autre")
        elif not self.paid:
            self.day = ""
            if not (self.shared_by or self.shared):  # partagée, elle peut être avancée ou collectée par quelqu'un : les autres lui doivent leur part
                self.payer_id = self.payer = None
        elif (self.shared_by or self.shared) and self.payer_id is None and self.payer is None:
            raise ValueError("une dépense partagée et payée a un payeur")
        return self


class Settings(BaseModel):
    public_url: Annotated[text(200), BeforeValidator(links.complete), StringConstraints(pattern=URL)] = ""
    smtp_host: Annotated[text(200), StringConstraints(pattern=r"^[A-Za-z0-9.-]*$")] = ""
    smtp_port: int = Field(587, ge=1, le=65535)
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_user: text(200) = ""
    smtp_password: str | None = Field(None, max_length=500)  # absent : inchangé
    from_name: text(120) = ""
    from_email: Email = ""
    phone_prefix: Annotated[str, StringConstraints(pattern=r"^[1-9]\d{0,2}$")] = "33"
    sms_mode: Literal["", "local", "cloud", "private"] = ""
    sms_url: Annotated[text(200), BeforeValidator(links.complete), StringConstraints(pattern=URL)] = ""
    sms_user: text(200) = ""
    sms_password: str | None = Field(None, max_length=500)
    sms_sim: int = Field(0, ge=0, le=3)
    # Plafonds volontairement bas : un forfait personnel n'est pas fait pour l'envoi en masse.
    sms_hour: int = Field(20, ge=1, le=60)
    sms_day: int = Field(50, ge=1, le=200)
    sms_people: int = Field(150, ge=1, le=250)
    sms_from: int = Field(9, ge=7, le=21)
    sms_to: int = Field(20, ge=8, le=22)
    free_alerts: bool = False
    free_user: Annotated[text(20), StringConstraints(pattern=r"^\d*$")] = ""
    free_key: str | None = Field(None, max_length=300)


class Test(BaseModel):
    to: Annotated[Email, Field(min_length=3)]


class TestSms(BaseModel):
    to: text(40, 6)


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


def _money(lines, bills, people):
    """Budget : le prix de chaque prestation, ou ses paiements s'ils le dépassent, et les dépenses sans prestation. Annulée, une prestation ne coûte que ce qui est payé."""
    total = {"planned": 0, "booked": 0, "paid": 0}
    for x in lines:
        x["total"] = x["amount"] * (people["expected"] if x["per_person"] else 1)
        for q in x["quotes"]:
            q["total"] = q["amount"] * (people["expected"] if q["per_person"] else 1)
        mine = [b for b in bills if b["line_id"] == x["id"]]
        x["paid"], billed = sum(b["amount"] for b in mine if b["paid"]), sum(b["amount"] for b in mine)
        x["cost"] = x["paid"] if x["status"] == "annule" else max(x["total"], billed)
        total["planned"] += x["cost"]
        total["booked"] += min(x["cost"], billed) if x["status"] in ("idee", "devis") else x["cost"]
    loose = sum(b["amount"] for b in bills if b["line_id"] is None)
    return {"planned": total["planned"] + loose, "booked": total["booked"] + loose, "paid": sum(b["amount"] for b in bills if b["paid"])}


@app.get("/api/state")
def state(request: Request):
    s = ctx.store.settings()
    known = {flag: bool(s.pop(key)) for key, flag in SECRETS.items()}
    return {"name": NAME, "version": VERSION, "addon": ADDON, "dev": DEV, "direct": not _ingress(request), "events": ctx.store.rows("SELECT id, title, day FROM events ORDER BY day='', day DESC, id DESC"),
            "settings": s | known, "sms": ctx.texter.status(), "free_error": ctx.store.get("free_error", ""), "mail": checks.state(ctx.store, "mail"), "mail_ready": checks.working(ctx.store, "mail")}


@app.get("/api/events/{event_id}")
def show_event(event_id: int):
    event, settings = _event(event_id), ctx.store.settings()
    everyone = ctx.store.rows("SELECT * FROM households WHERE event_id=?", event_id)
    houses, requests = [h for h in everyone if not h["pending"]], [h for h in everyone if h["pending"]]
    last = {m["household_id"]: m for m in ctx.store.rows(
        "SELECT m.household_id, m.kind, m.channel, m.status, m.message, m.updated FROM mails m JOIN households h ON h.id=m.household_id WHERE h.event_id=? ORDER BY m.id", event_id)}
    votes, asked = polls.load(ctx.store, event_id), _asked(event_id)
    for h in houses:
        h |= {"link": mailer.link(settings, h), "mail": last.get(h["id"]), "to_vote": len(polls.waiting(votes, h["id"])), "asked": asked.get(h["id"], 0)} | _texts(event, settings, h)
        del h["token"]
    houses.sort(key=lambda h: guests.norm(h["name"]))
    for r in requests:
        r["match"] = guests.match(r, houses, settings["phone_prefix"])
        del r["token"]
    lines = ctx.store.rows("SELECT * FROM lines WHERE event_id=? ORDER BY id", event_id)
    shared = sharing.load(ctx.store, event_id)
    quotes = ctx.store.rows("SELECT q.* FROM quotes q JOIN lines l ON l.id=q.line_id WHERE l.event_id=? ORDER BY q.id", event_id)
    for x in lines:
        x["quotes"] = [q for q in quotes if q["line_id"] == x["id"]]
    people, link = _people(houses), mailer.join_link(settings, event)
    del event["join_token"]
    return {"requests": requests, "join": {"link": link, "texts": pages.common(event, link, people["yes"]) if link else {}}, "event": event | {"closed": ctx.is_closed(event), "when": pages.when(event), "when_en": pages.when(event, "en")}, "households": houses, "lines": lines, "people": people,
            "money": _money(lines, [e for e in shared["expenses"] if e["kind"] == "frais"], people), "polls": votes, "sharing": shared, "pending": sum(bool(h["mail"]) and h["mail"]["status"] in ("attente", "encours") for h in houses)}


def _texts(event, settings, house):
    """Numéro et messages prêts à envoyer. auto : la passerelle n'écrit qu'aux portables du pays réglé."""
    number, link = phones.normalize(house["phone"], settings["phone_prefix"]), mailer.link(settings, house)
    texts = {}
    for kind in ("invitation", "rappel", "sondage") if link else ():
        text = pages.short(event, house, kind, link)
        sms = phones.simplify(text)
        texts[kind] = {"subject": pages.subject(event, kind), "text": text, "sms": sms, "parts": phones.parts(sms)}
    return {"number": number, "auto": bool(number) and number.startswith(settings["phone_prefix"]), "texts": texts}


def _asked(event_id):
    """Date du dernier message de sondage reçu par chaque foyer."""
    return {r["id"]: r["at"] for r in ctx.store.rows("SELECT m.household_id id, MAX(m.updated) at FROM mails m JOIN households h ON h.id=m.household_id "
                                                     "WHERE h.event_id=? AND m.kind='sondage' AND m.status='envoye' GROUP BY m.household_id", event_id)}


# --- Fêtes --------------------------------------------------------------------
def _dates(body):
    if body.end_day and not body.day:
        raise HTTPException(400, "Indiquez la date de début avant la date de fin")
    if body.end_day and body.end_day < body.day:
        raise HTTPException(400, "La fête finit avant de commencer : vérifiez les dates")
    if body.end_day == body.day:
        body.end_day = ""


@app.post("/api/events")
def add_event(body: Event):
    _dates(body)
    return {"id": ctx.store.insert("events", **body.model_dump(), created=time.time())}


@app.put("/api/events/{event_id}")
def edit_event(event_id: int, body: Event):
    _event(event_id)
    _dates(body)
    with ctx.store.tx():
        ctx.store.update("events", event_id, **body.model_dump())
        _drop_waiting(event_id, body.silent.split())  # ce qui attendait ne part plus
    return {"ok": True}


@app.delete("/api/events/{event_id}")
def delete_event(event_id: int):
    _event(event_id)
    ctx.store.run("DELETE FROM events WHERE id=?", event_id)
    return {"ok": True}


@app.post("/api/events/{event_id}/join")
def set_join(event_id: int, body: Join):
    """Ouvre ou ferme les inscriptions par le lien commun. renew : l'ancien lien cesse de marcher."""
    with ctx.store.lock:
        token = _event(event_id)["join_token"]
        ctx.store.update("events", event_id, join_open=body.open, join_place=body.show_place, join_check=body.check, join_reach=body.reach, join_token=new_token() if body.renew or not token else token)
    return {"ok": True}


@app.get("/api/events/{event_id}/join.png")
def join_code(event_id: int):
    link = mailer.join_link(ctx.store.settings(), _event(event_id))
    if not link:
        raise HTTPException(404, "Élément introuvable, rechargez la page")
    return Response(qr.png(link), media_type="image/png")


@app.get("/api/illustration.jpg")
def illustration():
    """Image proposée quand la fête n'en a pas."""
    return FileResponse(WEB / "guirlandes.jpg", media_type="image/jpeg")


@app.get("/api/events/{event_id}/picture.jpg")
def show_picture(event_id: int):
    found = ctx.store.one("SELECT data FROM pictures WHERE event_id=?", event_id)
    if not found:
        raise HTTPException(404, "Élément introuvable, rechargez la page")
    return Response(found["data"], media_type="image/jpeg")


@app.post("/api/events/{event_id}/picture")
async def add_picture(event_id: int, request: Request):
    raw = b""
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > picture.MAX_SIZE:
            raise HTTPException(413, "Image trop lourde : 2 Mo au plus")
    return await run_in_threadpool(_save_picture, event_id, raw)


def _save_picture(event_id, raw):
    _event(event_id)
    try:
        data = picture.clean(raw)
    except picture.Refused as err:
        raise HTTPException(400, str(err)) from err
    with ctx.store.tx():
        ctx.store.run("INSERT INTO pictures VALUES (?,?) ON CONFLICT(event_id) DO UPDATE SET data=excluded.data", event_id, data)
        ctx.store.update("events", event_id, picture=hashlib.sha256(data).hexdigest()[:12], frame="")
    return {"ok": True}


@app.delete("/api/events/{event_id}/picture")
def delete_picture(event_id: int):
    _event(event_id)
    with ctx.store.tx():
        ctx.store.run("DELETE FROM pictures WHERE event_id=?", event_id)
        ctx.store.update("events", event_id, picture="", frame="")
    return {"ok": True}


@app.put("/api/events/{event_id}/picture/frame")
def frame_picture(event_id: int, body: Frame):
    if not _event(event_id)["picture"]:
        raise HTTPException(404, "Élément introuvable, rechargez la page")
    ctx.store.update("events", event_id, frame=" ".join(f"{n:.4f}" for n in (body.x, body.y, body.w, body.h)))
    return {"ok": True}


SAMPLE = {"id": 0, "token": "apercu", "name": "Famille Exemple", "adults": 2, "children": 1, "answer": "", "r_adults": 0, "r_children": 0, "diet": "", "comment": ""}


@app.get("/api/events/{event_id}/preview")
def preview(event_id: int, kind: Literal["page", "invitation", "rappel", "sondage"] = "page"):
    event, votes = _event(event_id), polls.load(ctx.store, event_id, open_only=True)
    if kind == "page":
        return HTMLResponse(pages.invitation(event, SAMPLE, css="../../style.css", polls=votes, lang=event["lang"], photo="picture.jpg" if event["picture"] else ""))
    _, _, html = pages.mail(event, SAMPLE, kind, "https://exemple.invalid/", [p["question"] for p in votes])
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
    with ctx.store.tx():
        ctx.store.run("DELETE FROM aliases WHERE household_id=?", house_id)
        ctx.store.update("households", house_id, token=new_token())
    return {"ok": True}


@app.post("/api/households/{house_id}/accept")
def accept_request(house_id: int, body: Accept):
    """Valide une inscription : nouveau foyer, ou réponse d'un foyer déjà dans la liste. Le lien reçu à l'inscription marche toujours."""
    with ctx.store.tx():
        new = _row("households", house_id)
        if not new["pending"]:
            raise HTTPException(409, "Cette inscription est déjà validée, rechargez la page")
        if body.into is None:
            ctx.store.update("households", house_id, pending=0, accepted=1)
            return {"id": house_id}
        old = _row("households", body.into)
        if old["event_id"] != new["event_id"] or old["pending"]:
            raise HTTPException(404, "Foyer introuvable")
        given = {k: new[k] for k in ("answer", "r_adults", "r_children", "diet", "comment", "answered", "answered_by")} if new["answer"] else {}
        given["diet"] = new["diet"] or old["diet"]  # ce que l'organisateur avait noté reste
        ctx.store.update("households", old["id"], email=old["email"] or new["email"], phone=old["phone"] or new["phone"], accepted=1, **given)
        polls.move(ctx.store, house_id, old["id"])
        ctx.store.run("UPDATE OR IGNORE mails SET household_id=? WHERE household_id=?", old["id"], house_id)  # le lien promis part quand même
        ctx.store.run("DELETE FROM households WHERE id=?", house_id)
        ctx.store.insert("aliases", token=new["token"], household_id=old["id"])
    return {"id": old["id"]}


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
        known, new = {guests.norm(r["name"]) for r in ctx.store.rows("SELECT name FROM households WHERE event_id=? AND pending=0", event_id)}, []
        for h in found:
            key = guests.norm(h["name"])
            if key in known:
                warnings.append(f"{h['name']} : déjà dans la liste, non repris")
                continue
            known.add(key)
            came = h["answer"] in ("oui", "peutetre")
            new.append(h | {"r_adults": h["adults"] if came else 0, "r_children": h["children"] if came else 0})
        if not dry:
            with ctx.store.tx():
                for h in new:
                    ctx.store.add_household(event_id, **h, **_answered(h))
    return {"items": new, "warnings": warnings[:100], "added": 0 if dry else len(new)}


@app.get("/api/events/{event_id}/export.csv")
def export_guests(event_id: int, lang: Literal["fr", "en"] = "fr"):
    _event(event_id)
    settings = ctx.store.settings()
    houses = sorted(ctx.store.rows("SELECT * FROM households WHERE event_id=? AND pending=0", event_id), key=lambda h: guests.norm(h["name"]))
    return Response(guests.export(houses, lambda h: mailer.link(settings, h), lang), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{"guests" if lang == "en" else "invites"}.csv"'})


# --- Mails --------------------------------------------------------------------
@app.post("/api/events/{event_id}/mails")
def send_mails(event_id: int, body: Mails):
    event, settings, now, added = _event(event_id), ctx.store.settings(), time.time(), 0
    sms = body.channel == "sms"
    _may_write(event, body.kind)
    if not checks.passed(ctx.store, body.channel) or not settings["public_url"]:
        raise HTTPException(400, f"Complétez d'abord l'adresse publique et l'envoi de {'SMS' if sms else 'mails'} dans les réglages, avec un essai réussi")
    if ctx.is_closed(event):
        raise HTTPException(400, "Les réponses sont closes pour cette fête")
    votes, asked = polls.load(ctx.store, event_id, open_only=True), _asked(event_id)
    if body.kind == "sondage" and not votes:
        raise HTTPException(400, "Aucun sondage ouvert")
    with ctx.store.lock:
        for house_id in dict.fromkeys(body.ids):
            h = ctx.store.one("SELECT * FROM households WHERE id=? AND event_id=? AND pending=0", house_id, event_id)
            if not h or not (_texts(event, settings, h)["auto"] if sms else h["email"]) or (body.kind == "rappel" and (h["answer"] or now - max(h["invited"], h["reminded"]) < REMIND_GAP)):
                continue
            if sms and body.kind == "invitation" and now - h["invited"] < REMIND_GAP:
                continue
            if body.kind == "sondage" and (not polls.waiting(votes, house_id) or now - asked.get(house_id, 0) < REMIND_GAP):
                continue
            try:
                ctx.store.insert("mails", household_id=house_id, kind=body.kind, channel=body.channel, status="attente", created=now, updated=now)
                added += 1
            except sqlite3.IntegrityError:  # déjà un message en route
                pass
    (ctx.texter if sms else ctx.mailer).wake.set()
    return {"added": added, "skipped": len(set(body.ids)) - added}


@app.delete("/api/events/{event_id}/mails")
def cancel_mails(event_id: int):
    _event(event_id)
    return {"cancelled": _drop_waiting(event_id)}


def _drop_waiting(event_id, kinds=KINDS):
    return sum(ctx.store.run("DELETE FROM mails WHERE status='attente' AND kind=? AND household_id IN (SELECT id FROM households WHERE event_id=?)", kind, event_id).rowcount for kind in kinds)


def _may_write(event, kind):
    if kind in event["silent"].split():
        raise HTTPException(400, "Cet envoi est désactivé dans les réglages de cette fête")


@app.post("/api/households/{house_id}/sent")
def note_sent(house_id: int, body: Sent):
    """Message envoyé à la main depuis le téléphone de l'organisateur, qui le signale."""
    _row("households", house_id)
    _note(house_id, body.kind, body.channel)
    return {"ok": True}


def _note(house_id, kind, channel):
    now = time.time()
    with ctx.store.tx():
        ctx.store.insert("mails", household_id=house_id, kind=kind, channel=channel, status="envoye", created=now, updated=now)
        if kind != "sondage":
            ctx.store.update("households", house_id, **{"reminded" if kind == "rappel" else "invited": now})


@app.post("/api/households/{house_id}/mail")
def mail_now(house_id: int, body: Letter):
    """Envoie tout de suite un mail à un seul foyer, avec le texte relu par l'organisateur."""
    house, settings = _row("households", house_id), ctx.store.settings()
    event = _event(house["event_id"])
    _may_write(event, body.kind)
    if not checks.passed(ctx.store, "mail") or not settings["public_url"]:
        raise HTTPException(400, "Complétez d'abord l'adresse publique et l'envoi de mails dans les réglages, avec un essai réussi")
    if house["pending"] or not house["email"]:
        raise HTTPException(400, "Pas d'adresse mail pour ce foyer")
    letter = pages.letter(event, body.kind, body.text, mailer.link(settings, house))
    try:
        mailer.deliver(settings, mailer.build(settings, house["email"], *letter))
    except mailer.MailError as err:
        if err.server:
            checks.record(ctx.store, "mail", settings, str(err))
        raise HTTPException(400, str(err)) from err
    checks.record(ctx.store, "mail", settings)
    _note(house_id, body.kind, "mail")
    return {"ok": True}


@app.post("/api/sms/resume")
def resume_sms():
    ctx.texter.resume()
    return {"ok": True}


# --- Budget -------------------------------------------------------------------
def _save_line(event_id, body, line_id=None):
    data = body.model_dump(exclude={"quotes"})
    with ctx.store.tx():
        if line_id:
            ctx.store.update("lines", line_id, **data)
            ctx.store.run("DELETE FROM quotes WHERE line_id=?", line_id)
        else:
            line_id = ctx.store.insert("lines", event_id=event_id, created=time.time(), **data)
        for q in body.quotes:
            ctx.store.insert("quotes", line_id=line_id, **q.model_dump())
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
    """Ce qui restait à payer s'en va avec la prestation. Ce qui est payé l'est vraiment : la dépense reste, sans prestation, avec son nom."""
    with ctx.store.tx():
        line = _row("lines", line_id)
        ctx.store.run("DELETE FROM expenses WHERE line_id=? AND paid=0", line_id)
        for e in ctx.store.rows("SELECT id, label FROM expenses WHERE line_id=?", line_id):
            ctx.store.update("expenses", e["id"], label=f"{line['label']} : {e['label']}"[:120])
        ctx.store.run("DELETE FROM lines WHERE id=?", line_id)
    return {"ok": True}


# --- Sondages -----------------------------------------------------------------
@app.post("/api/events/{event_id}/polls")
def add_poll(event_id: int, body: Poll):
    _event(event_id)
    return {"id": polls.save(ctx.store, event_id, body.model_dump())}


@app.put("/api/polls/{poll_id}")
def edit_poll(poll_id: int, body: Poll):
    with ctx.store.lock:
        old = _row("polls", poll_id)
        if old["closed"]:
            raise HTTPException(400, "Ce sondage est clos : rouvrez-le pour le modifier")
        if ctx.store.one("SELECT 1 FROM ballots WHERE poll_id=?", poll_id) and (body.kind, body.multiple) != (old["kind"], bool(old["multiple"])):
            raise HTTPException(400, "Des invités ont déjà voté : le type de sondage ne peut plus changer")
        polls.save(ctx.store, old["event_id"], body.model_dump(), poll_id)
    return {"ok": True}


@app.post("/api/polls/{poll_id}/close")
def close_poll(poll_id: int, body: Closing):
    """Clôt le sondage. Le choix retenu devient la date ou le lieu de la fête."""
    with ctx.store.tx():
        poll = _row("polls", poll_id)
        if body.option_id is not None:
            option = _row("poll_options", body.option_id)
            if option["poll_id"] != poll_id:
                raise HTTPException(404, "Choix introuvable")
            field = {"date": "day", "lieu": "place"}.get(poll["kind"])
            if field:
                more = _moved(_event(poll["event_id"]), option["label"]) if field == "day" else {}
                ctx.store.update("events", poll["event_id"], **{field: option["label"]}, **more)
        ctx.store.update("polls", poll_id, closed=1, winner=body.option_id)
    return {"ok": True}


def _moved(event, day):
    """Une fête de plusieurs jours garde sa durée quand sa date change."""
    if not event["end_day"]:
        return {}
    return {"end_day": (date.fromisoformat(day) + (date.fromisoformat(event["end_day"]) - date.fromisoformat(event["day"]))).isoformat()}


@app.post("/api/polls/{poll_id}/reopen")
def reopen_poll(poll_id: int):
    _row("polls", poll_id)
    ctx.store.update("polls", poll_id, closed=0, winner=None)
    return {"ok": True}


@app.delete("/api/polls/{poll_id}")
def delete_poll(poll_id: int):
    _row("polls", poll_id)
    ctx.store.run("DELETE FROM polls WHERE id=?", poll_id)
    return {"ok": True}


# --- Dépenses et partage --------------------------------------------------------
def _sharer(event_id, body):
    if body.household_id is not None and _row("households", body.household_id)["event_id"] != event_id:
        raise HTTPException(404, "Foyer introuvable")
    return body.model_dump()


@app.post("/api/events/{event_id}/sharers")
def add_sharer(event_id: int, body: Sharer):
    _event(event_id)
    try:
        return {"id": ctx.store.insert("sharers", event_id=event_id, **_sharer(event_id, body))}
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Ce foyer participe déjà") from None


def _who(event_id, who):
    """Numéro de ce participant, créé s'il ne l'était pas encore."""
    if who.household_id is not None:
        house = _row("households", who.household_id)
        if house["event_id"] != event_id:
            raise HTTPException(404, "Foyer introuvable")
        found = ctx.store.one("SELECT id FROM sharers WHERE event_id=? AND household_id=?", event_id, house["id"])
        parts = house["r_adults"] if house["answer"] in ("oui", "peutetre") else house["adults"]
        return found["id"] if found else ctx.store.insert("sharers", event_id=event_id, household_id=house["id"], name=house["name"], parts=min(50, max(1, parts)))
    if who.sharer_id is not None:
        if _row("sharers", who.sharer_id)["event_id"] != event_id:
            raise HTTPException(404, "Élément introuvable, rechargez la page")
        return who.sharer_id
    if who.name:
        found = ctx.store.one("SELECT id FROM sharers WHERE event_id=? AND household_id IS NULL AND name=?", event_id, who.name)
        return found["id"] if found else ctx.store.insert("sharers", event_id=event_id, name=who.name)
    return None


@app.put("/api/events/{event_id}/payee")
def set_payee(event_id: int, body: Payee):
    _event(event_id)
    with ctx.store.tx():
        who = _who(event_id, body)
        ctx.store.run("UPDATE sharers SET host=0 WHERE event_id=?", event_id)
        if who is not None:
            ctx.store.update("sharers", who, host=1)
            ctx.store.update("events", event_id, **sharing.ways(body.pay_to, body.pay_pal, body.pay_url))
    return {"ok": True}


@app.put("/api/sharers/{sharer_id}")
def edit_sharer(sharer_id: int, body: Sharer):
    old = _row("sharers", sharer_id)
    ctx.store.update("sharers", sharer_id, **body.model_dump() | {"household_id": old["household_id"]})
    return {"ok": True}


@app.delete("/api/sharers/{sharer_id}")
def delete_sharer(sharer_id: int):
    with ctx.store.lock:
        _row("sharers", sharer_id)
        if ctx.store.one("SELECT 1 FROM expenses WHERE payer_id=? UNION SELECT 1 FROM expense_for WHERE sharer_id=?", sharer_id, sharer_id):
            raise HTTPException(409, "Cette personne figure dans une dépense : retirez-la d'abord de la dépense")
        ctx.store.run("DELETE FROM sharers WHERE id=?", sharer_id)
    return {"ok": True}


def _save_expense(event_id, body, expense_id=None):
    data = body.model_dump(exclude={"shared_by", "shared", "payer"}) | {"declared": 0}  # enregistrer vaut vérification
    with ctx.store.tx():
        parts = {k: 0 for k in body.shared_by}
        if expense_id:
            parts |= {r["sharer_id"]: r["parts"] for r in ctx.store.rows("SELECT * FROM expense_for WHERE expense_id=?", expense_id) if r["sharer_id"] in parts}
        for share in body.shared:
            who = _who(event_id, share)
            if who is None:
                raise HTTPException(400, "Participant inconnu, rechargez la page")
            parts[who] = share.parts
        if body.payer:
            data["payer_id"] = _who(event_id, body.payer)
        known = {r["id"] for r in ctx.store.rows("SELECT id FROM sharers WHERE event_id=?", event_id)}
        if not (set(parts) | {data["payer_id"]}) - {None} <= known or data["paid"] and parts and data["payer_id"] is None:
            raise HTTPException(400, "Participant inconnu, rechargez la page")
        if body.line_id is not None and _row("lines", body.line_id)["event_id"] != event_id:
            raise HTTPException(400, "Prestation inconnue, rechargez la page")
        if expense_id:
            ctx.store.update("expenses", expense_id, **data)
            ctx.store.run("DELETE FROM expense_for WHERE expense_id=?", expense_id)
        else:
            expense_id = ctx.store.insert("expenses", event_id=event_id, **data)
        for sharer_id, count in parts.items():
            ctx.store.insert("expense_for", expense_id=expense_id, sharer_id=sharer_id, parts=count)
    return {"id": expense_id}


@app.post("/api/events/{event_id}/expenses")
def add_expense(event_id: int, body: Expense):
    _event(event_id)
    return _save_expense(event_id, body)


@app.put("/api/expenses/{expense_id}")
def edit_expense(expense_id: int, body: Expense):
    return _save_expense(_row("expenses", expense_id)["event_id"], body, expense_id)


@app.delete("/api/expenses/{expense_id}")
def delete_expense(expense_id: int):
    _row("expenses", expense_id)
    ctx.store.run("DELETE FROM expenses WHERE id=?", expense_id)
    return {"ok": True}


# --- Export et import de fêtes ------------------------------------------------
MODELS = {"events": Event, "households": Household, "lines": Line, "quotes": Quote, "sharers": Sharer, "payee": Payee, "poll": Poll, "expense": Expense, "frame": Frame}


@app.get("/api/parties/export")
def export_parties(ids: Annotated[str, StringConstraints(pattern=r"^(\d{1,9}(,\d{1,9})*)?$")] = "", settings: bool = True):
    """Un fichier avec les fêtes demandées, ou toutes, et les réglages de l'application sans leurs mots de passe."""
    wanted = [int(n) for n in ids.split(",")] if ids else [r["id"] for r in ctx.store.rows("SELECT id FROM events ORDER BY id")]
    data = json.dumps(transfer.dump(ctx.store, wanted, settings), ensure_ascii=False)
    return Response(data, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="nidoparty-{date.today().isoformat()}.json"'})


@app.post("/api/parties/import")
async def import_parties(request: Request, pick: Annotated[str, StringConstraints(pattern=r"^(\d{1,4}(,\d{1,4})*)?$")] = "",
                         settings: Annotated[str, StringConstraints(pattern=r"^((address|mail|sms|free)(,(address|mail|sms|free))*)?$")] = ""):
    """Sans choix, dit seulement ce que contient le fichier. pick : rang des fêtes à ajouter. settings : blocs de réglages à reprendre."""
    parts, size = [], 0
    async for chunk in request.stream():
        parts.append(chunk)
        size += len(chunk)
        if size > transfer.MAX_SIZE:
            raise HTTPException(413, "Fichier trop lourd : 40 Mo au plus")
    return await run_in_threadpool(_import_parties, b"".join(parts), pick, settings)


def _import_parties(raw, pick, settings):
    try:
        data = transfer.read(raw)
        found = data["parties"]
        if not pick and not settings:
            return {"parties": [transfer.about(ctx.store, p) for p in found], **transfer.offered(ctx.store, data, Settings)}
        chosen = {int(n) for n in pick.split(",") if n}
        new = transfer.merge(ctx.store, data, settings.split(","), Settings) if settings else None  # lus avant d'ajouter quoi que ce soit
        ids = transfer.load(ctx.store, [p for n, p in enumerate(found) if n in chosen], MODELS)
        if new:
            transfer.apply(ctx.store, new)
        return {"ids": ids}
    except transfer.Refused as err:
        raise HTTPException(400, str(err)) from err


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
    _check_sms(old, data)
    if data["free_key"] is None:
        data["free_key"] = old["free_key"] if data["free_user"] else ""
    if data["free_alerts"] and not alerts.ready(data):
        raise HTTPException(400, "Alertes Free : renseignez l'identifiant et la clé")
    ctx.store.set("settings", data)
    ctx.store.set("free_error", "")
    for channel in checks.WATCHED:
        if not checks.same(channel, old, data):
            checks.forget(ctx.store, channel)
    return {"ok": True}


def _check_sms(old, data):
    if data["sms_from"] >= data["sms_to"]:
        raise HTTPException(400, "SMS : l'heure de fin doit suivre l'heure de début")
    data["sms_url"] = data["sms_url"].rstrip("/") if data["sms_mode"] in ("local", "private") else ""
    if data["sms_mode"] == "private" and not data["sms_url"].startswith("https://"):
        raise HTTPException(400, "Passerelle SMS : un serveur privé doit avoir une adresse en https")
    if data["sms_mode"] == "local" and not data["sms_url"]:
        raise HTTPException(400, "Passerelle SMS : indiquez l'adresse du téléphone")
    place = lambda s: (s["sms_mode"], s["sms_url"], s["sms_user"])  # noqa: E731
    moved = place(data) != place(old)
    if data["sms_password"] is None:
        if data["sms_mode"] and old["sms_password"] and moved:
            raise HTTPException(400, "La passerelle SMS ou son identifiant a changé : ressaisissez son mot de passe")
        data["sms_password"] = old["sms_password"]
    if not data["sms_mode"]:
        data |= {"sms_user": "", "sms_password": ""}
    elif not texter.ready(data):
        raise HTTPException(400, "Passerelle SMS : renseignez l'identifiant et le mot de passe")
    if moved:  # l'ancienne passerelle ne dira plus ce qu'est devenu son dernier SMS
        ctx.store.run("UPDATE mails SET status='erreur', message='Passerelle changée, SMS peut-être reçu' WHERE channel='sms' AND status='encours'")


@app.post("/api/settings/test")
def test_mail(body: Test):
    settings = ctx.store.settings()
    if not mailer.ready(settings):
        raise HTTPException(400, "Renseignez le serveur de mail et l'adresse d'expédition")
    try:
        mailer.deliver(settings, mailer.build(settings, body.to, f"Essai de {NAME}", f"L'envoi de mails fonctionne.\n\n{NAME}\n"))
    except mailer.MailError as err:
        if err.server:
            checks.record(ctx.store, "mail", settings, str(err))
        raise HTTPException(400, str(err)) from err
    checks.record(ctx.store, "mail", settings)
    ctx.mailer.wake.set()
    return {"ok": True}


@app.post("/api/settings/test-sms")
def test_sms(body: TestSms):
    settings = ctx.store.settings()
    number = phones.normalize(body.to, settings["phone_prefix"])
    if not texter.ready(settings):
        raise HTTPException(400, "Enregistrez d'abord les réglages de la passerelle SMS")
    if not number.startswith(settings["phone_prefix"]):
        raise HTTPException(400, "Numéro de portable non reconnu")
    if error := ctx.texter.test(settings, number):
        raise HTTPException(400, error)
    return {"ok": True}


@app.post("/api/settings/test-free")
def test_free():
    settings = ctx.store.settings()
    if not alerts.ready(settings):
        raise HTTPException(400, "Enregistrez d'abord l'identifiant et la clé Free")
    code = alerts.send(settings, phones.simplify(f"Essai de {NAME} : les alertes fonctionnent."))
    if code != 200:
        raise HTTPException(400, alerts.explain(code))
    ctx.store.set("free_error", "")
    return {"ok": True}
