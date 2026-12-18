"""Beheerderslogin voor de instellingen.

- Eén beheerderswachtwoord, opgeslagen als scrypt-hash in data/admin_password (nooit als tekst).
  Instellen of wijzigen: python scripts/set_password.py
  Zolang er geen wachtwoord is, blijven de instellingen dicht (er is geen standaardwachtwoord).
- Na inloggen een ondertekende sessiecookie (HttpOnly, SameSite=Strict), die na SESSION_HOURS verloopt.
- Elke beveiligde POST moet het CSRF-token van de sessie meesturen (header X-CSRF-Token of formulierveld).
- Na MAX_POGINGEN foute pogingen per IP-adres wordt inloggen een tijd geblokkeerd.
"""

from __future__ import annotations

import hmac
import os
import secrets
import threading
import time
from datetime import timedelta
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import config

MIN_LENGTE = 8
MAX_POGINGEN = 5
BLOKKADE_SECONDEN = 15 * 60

_pogingen: dict[str, list[float]] = {}
_pogingen_lock = threading.Lock()


# --- Wachtwoord ---

def wachtwoord_ingesteld() -> bool:
    return config.ADMIN_PASSWORD_FILE.exists() and config.ADMIN_PASSWORD_FILE.read_text().strip() != ""


def zet_wachtwoord(wachtwoord: str) -> None:
    if len(wachtwoord) < MIN_LENGTE:
        raise ValueError(f"Het wachtwoord moet minstens {MIN_LENGTE} tekens hebben.")
    _schrijf_geheim(config.ADMIN_PASSWORD_FILE, generate_password_hash(wachtwoord))


def controleer_wachtwoord(wachtwoord: str) -> bool:
    if not wachtwoord_ingesteld():
        return False
    return check_password_hash(config.ADMIN_PASSWORD_FILE.read_text().strip(), wachtwoord)


def _schrijf_geheim(pad: Path, inhoud: str) -> None:
    """Schrijf een geheim bestand dat alleen de eigenaar mag lezen."""
    pad.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(pad, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(inhoud)
    try:
        os.chmod(pad, 0o600)
    except OSError:
        pass  # Windows kent geen Unix-rechten


def _secret_key() -> str:
    """Sleutel waarmee Flask de sessiecookie ondertekent: uit SNACKBOX_SECRET_KEY of een bewaard willekeurig bestand."""
    if os.environ.get("SNACKBOX_SECRET_KEY"):
        return os.environ["SNACKBOX_SECRET_KEY"]
    pad = config.SECRET_KEY_FILE
    if pad.exists() and pad.read_text().strip():
        return pad.read_text().strip()
    sleutel = secrets.token_hex(32)
    _schrijf_geheim(pad, sleutel)
    return sleutel


# --- Blokkade na te veel foute pogingen ---

def _ip() -> str:
    return request.remote_addr or "onbekend"


def geblokkeerd_seconden() -> int:
    """Hoeveel seconden dit IP-adres nog moet wachten (0 = mag proberen)."""
    nu = time.monotonic()
    with _pogingen_lock:
        recent = [t for t in _pogingen.get(_ip(), []) if nu - t < BLOKKADE_SECONDEN]
        _pogingen[_ip()] = recent
        if len(recent) < MAX_POGINGEN:
            return 0
        return int(BLOKKADE_SECONDEN - (nu - recent[0])) + 1


def registreer_fout() -> None:
    with _pogingen_lock:
        _pogingen.setdefault(_ip(), []).append(time.monotonic())


def wis_fouten() -> None:
    with _pogingen_lock:
        _pogingen.pop(_ip(), None)


# --- Sessie ---

def is_ingelogd() -> bool:
    return session.get("admin") is True


def log_in() -> None:
    session.clear()  # nieuwe sessie, tegen sessie-fixatie
    session.permanent = True
    session["admin"] = True
    session["csrf"] = secrets.token_urlsafe(32)


def log_uit() -> None:
    session.clear()


def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def csrf_ok() -> bool:
    verwacht = session.get("csrf")
    gekregen = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token") or ""
    return bool(verwacht) and hmac.compare_digest(verwacht, gekregen)


def veilige_volgende(doel: str | None) -> str:
    """Alleen doorsturen naar een pad op deze site, nooit naar een ander domein."""
    if doel:
        delen = urlsplit(doel)
        if not delen.scheme and not delen.netloc and doel.startswith("/") and not doel.startswith("//"):
            return doel
    return url_for("instellingen")


def login_vereist(view):
    """Pagina's sturen naar de login; API's geven 401. POST-verzoeken hebben ook een geldig CSRF-token nodig."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_ingelogd():
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "Log eerst in"}), 401
            return redirect(url_for("login", next=request.full_path.rstrip("?")))
        if request.method == "POST" and not csrf_ok():
            abort(400, "Ongeldig of ontbrekend CSRF-token. Ververs de pagina en probeer opnieuw.")
        return view(*args, **kwargs)

    return wrapper


# --- Gedeelde sleutel tussen Pi en server ---

MIN_SLEUTEL_LENGTE = 24


def gedeelde_sleutel() -> str:
    """De sleutel uit SNACKBOX_SHARED_KEY of data/shared_key. Leeg als er geen is."""
    if os.environ.get("SNACKBOX_SHARED_KEY", "").strip():
        return os.environ["SNACKBOX_SHARED_KEY"].strip()
    pad = config.SHARED_KEY_FILE
    return pad.read_text().strip() if pad.exists() else ""


def maak_gedeelde_sleutel() -> str:
    sleutel = secrets.token_urlsafe(32)
    _schrijf_geheim(config.SHARED_KEY_FILE, sleutel)
    return sleutel


def zet_gedeelde_sleutel(sleutel: str) -> None:
    sleutel = sleutel.strip()
    if len(sleutel) < MIN_SLEUTEL_LENGTE or any(c.isspace() for c in sleutel):
        raise ValueError(f"De sleutel moet minstens {MIN_SLEUTEL_LENGTE} tekens zonder spaties hebben.")
    _schrijf_geheim(config.SHARED_KEY_FILE, sleutel)


def sleutel_vereist(view):
    """Voor de Pi -> server endpoints: header 'Authorization: Bearer <gedeelde sleutel>' is verplicht."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        verwacht = gedeelde_sleutel()
        kop = request.headers.get("Authorization", "")
        gekregen = kop[len("Bearer "):] if kop.startswith("Bearer ") else ""
        if not verwacht or not hmac.compare_digest(verwacht.encode(), gekregen.encode()):
            return jsonify({"ok": False, "error": "Ongeldige of ontbrekende sleutel"}), 401
        return view(*args, **kwargs)

    return wrapper


def init_app(app: Flask) -> None:
    app.config.update(
        SECRET_KEY=_secret_key(),
        SESSION_COOKIE_NAME="snackbox_sessie",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=config.COOKIE_SECURE,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=config.SESSION_HOURS),
    )

    @app.context_processor
    def _auth_context():
        return {"ingelogd": is_ingelogd(), "csrf_token": csrf_token}
