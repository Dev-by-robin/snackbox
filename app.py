"""Flask webserver voor het Snackbox Dashboard & Hall of Shame (Raspberry Pi)."""

from __future__ import annotations

import atexit
import csv
import io
from datetime import datetime

from flask import Flask, Response, jsonify, redirect, render_template, request, url_for
from werkzeug.utils import secure_filename

import auth
import config
import db
import settings
from sensors import create_sensor_backend

if config.MODE == "sensor":
    raise SystemExit("SNACKBOX_MODE=sensor heeft geen webserver. Start sensor_main.py in plaats van app.py.")
if config.MODE == "dashboard" and not auth.gedeelde_sleutel():
    raise SystemExit("Geen gedeelde sleutel voor de Pi. Maak er een met: python3 scripts/shared_key.py")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_BYTES
auth.init_app(app)


@app.context_processor
def inject_refresh():
    return {"refresh_seconds": config.REFRESH_SECONDS, "box_name": config.BOX_NAME}

# Instellingen laden voordat de sensoren starten, zodat ze meteen de juiste waarden gebruiken
settings.laad()

# Initialiseer database bij opstarten
db.init_db()

sensor_backend = create_sensor_backend()
sensor_backend.start()
atexit.register(sensor_backend.stop)


@app.route("/")
def dashboard():
    """Hoofdpagina: Dashboard met inzichten (US5)."""
    stats = db.get_dashboard_stats()
    status = db.get_bak_status()
    recent = db.get_pakmomenten(limit=8)
    return render_template(
        "dashboard.html",
        active_page="dashboard",
        stats=stats,
        bak_status=status,
        recent_events=recent,
        buzzer_aan=config.BUZZER_ENABLED,
    )


@app.route("/hall-of-shame")
def hall_of_shame():
    """Fotopagina: Hall of Shame (US6) met nieuwste foto bovenaan."""
    persoon_filter = request.args.get("persoon", "alle")
    events = db.get_pakmomenten(limit=100, persoon=persoon_filter)
    stats = db.get_dashboard_stats()
    status = db.get_bak_status()
    personen = sorted({e["persoon"] for e in db.get_pakmomenten(limit=200)})
    return render_template(
        "hall_of_shame.html",
        active_page="hall_of_shame",
        events=events,
        personen=personen,
        selected_persoon=persoon_filter,
        stats=stats,
        bak_status=status,
    )


@app.route("/api/stats")
def api_stats():
    """Live data-endpoint voor automatische verversing (< 1 minuut eis US5/US6)."""
    return jsonify(
        {
            "stats": db.get_dashboard_stats(),
            "bak_status": db.get_bak_status(),
            "recent_events": db.get_pakmomenten(limit=8),
            "buzzer_aan": config.BUZZER_ENABLED,
        }
    )


@app.route("/api/events")
def api_events():
    """Haal alle pakmomenten op als JSON."""
    persoon = request.args.get("persoon", "alle")
    limit = min(int(request.args.get("limit", 100)), 250)
    return jsonify({"events": db.get_pakmomenten(limit=limit, persoon=persoon)})


@app.route("/api/events/<int:event_id>/tag", methods=["POST"])
def api_tag_event(event_id: int):
    """Tag handmatig wie er op de foto staat (US7 fallback)."""
    payload = request.get_json(silent=True) or {}
    persoon = str(payload.get("persoon", "Onbekend"))
    updated = db.tag_persoon(event_id, persoon)
    return jsonify({"ok": updated, "event_id": event_id, "persoon": persoon.strip() or "Onbekend"})


# --- Beheerderslogin (zie auth.py) ---

@app.route("/login", methods=["GET", "POST"])
def login():
    """Inloggen voor de instellingen. Zonder ingesteld wachtwoord blijft alles dicht."""
    volgende = auth.veilige_volgende(request.values.get("next"))
    if auth.is_ingelogd():
        return redirect(volgende)

    fout, status = None, 200
    if request.method == "POST":
        wacht = auth.geblokkeerd_seconden()
        if not auth.csrf_ok():
            fout, status = "De pagina was verlopen. Probeer het opnieuw.", 400
        elif wacht:
            fout, status = f"Te veel foute pogingen. Probeer het over {wacht // 60 + 1} minuten opnieuw.", 429
        elif auth.controleer_wachtwoord(request.form.get("wachtwoord", "")):
            auth.wis_fouten()
            auth.log_in()
            return redirect(volgende)
        else:
            auth.registreer_fout()
            fout, status = "Onjuist wachtwoord.", 401

    return render_template(
        "login.html",
        active_page="login",
        fout=fout,
        volgende=volgende,
        wachtwoord_ingesteld=auth.wachtwoord_ingesteld(),
    ), status


@app.route("/logout", methods=["POST"])
def logout():
    if auth.csrf_ok():
        auth.log_uit()
    return redirect(url_for("dashboard"))


@app.route("/instellingen")
@auth.login_vereist
def instellingen():
    """Instellingenpagina: drempels, geluid, dashboard en gegevensbeheer."""
    groepen: dict[str, list] = {}
    waarden = settings.huidig()
    for d in settings.DEFINITIES:
        groepen.setdefault(d["groep"], []).append({**d, "value": waarden[d["key"]]})
    return render_template(
        "instellingen.html",
        active_page="instellingen",
        groepen=groepen,
        bak_status=db.get_bak_status(),
        aantal_events=db.count_events(),
        kalibratie_aanwezig=config.CALIBRATION_PATH.exists(),
        db_pad=str(config.DB_PATH),
        foto_formaat="max" if config.PHOTO_SIZE is None else "x".join(map(str, config.PHOTO_SIZE)),
        # De server heeft zelf geen buzzer; in dashboard-modus kan hij dus niet testen.
        buzzer_test=config.MODE != "dashboard",
    )


@app.route("/api/settings", methods=["GET", "POST"])
@auth.login_vereist
def api_settings():
    if request.method == "GET":
        return jsonify({"settings": settings.huidig()})
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify({"ok": True, "settings": settings.sla_op(payload)})
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.route("/api/settings/reset", methods=["POST"])
@auth.login_vereist
def api_settings_reset():
    return jsonify({"ok": True, "settings": settings.reset()})


@app.route("/api/settings/test-buzzer", methods=["POST"])
@auth.login_vereist
def api_test_buzzer():
    test = getattr(sensor_backend, "test_buzzer", None)
    ok = bool(test and test())
    return jsonify({"ok": ok, "error": None if ok else "Geen buzzer beschikbaar"}), (200 if ok else 503)


# --- Uitwisseling met de Pi (alleen in modus 'dashboard'). Elk verzoek moet de gedeelde sleutel meesturen. ---

@app.route("/api/ingest/settings")
@auth.sleutel_vereist
def api_ingest_settings():
    """De Pi haalt hier elke sync-ronde de instellingen op; de server is de enige plek waar je ze wijzigt."""
    if config.MODE != "dashboard":
        return jsonify({"ok": False, "error": "alleen beschikbaar in dashboard-modus"}), 404
    return jsonify({"ok": True, "settings": settings.huidig()})


@app.route("/api/ingest/pakmoment", methods=["POST"])
@auth.sleutel_vereist
def api_ingest_pakmoment():
    """Ontvang een pakmoment (en foto) van de Pi. Een opnieuw verstuurd pakmoment geeft geen dubbele regel."""
    if config.MODE != "dashboard":
        return jsonify({"ok": False, "error": "alleen beschikbaar in dashboard-modus"}), 404

    bron_id = request.form.get("bron_id", "").strip()
    if not bron_id or len(bron_id) > 64:
        return jsonify({"ok": False, "error": "bron_id ontbreekt of is te lang"}), 400
    bestaand = db.get_pakmoment_id_by_bron(bron_id)
    if bestaand is not None:
        return jsonify({"ok": True, "event_id": bestaand, "dubbel": True})

    try:
        gram = float(request.form["gram"])
        ts = datetime.fromisoformat(request.form["timestamp"])
    except (KeyError, ValueError):
        return jsonify({"ok": False, "error": "gram of timestamp ontbreekt of is ongeldig"}), 400

    foto = request.files.get("foto")
    naam = secure_filename(request.form.get("foto_bestandsnaam", "")) or f"pak_{bron_id[:12]}.jpg"
    if not naam.lower().endswith((".jpg", ".jpeg")):
        return jsonify({"ok": False, "error": "alleen jpg-foto's"}), 400
    if foto is not None:
        config.PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
        if (config.PHOTOS_DIR / naam).exists():
            naam = f"{bron_id[:8]}_{naam}"
        foto.save(config.PHOTOS_DIR / naam)

    event_id = db.log_pakmoment(
        gram=gram,
        foto_bestandsnaam=naam,
        timestamp=ts,
        persoon=request.form.get("persoon", "Onbekend"),
        bron_id=bron_id,
    )
    return jsonify({"ok": True, "event_id": event_id, "dubbel": False}), 201


@app.route("/api/ingest/status", methods=["POST"])
@auth.sleutel_vereist
def api_ingest_status():
    """Ontvang de live status van de bak van de Pi (gewicht, sensorstatus, laatste melding)."""
    if config.MODE != "dashboard":
        return jsonify({"ok": False, "error": "alleen beschikbaar in dashboard-modus"}), 404
    payload = request.get_json(silent=True) or {}
    try:
        gewicht = float(payload["huidig_gewicht"])
    except (KeyError, TypeError, ValueError):
        return jsonify({"ok": False, "error": "huidig_gewicht ontbreekt of is ongeldig"}), 400
    db.update_bak_status(
        huidig_gewicht=gewicht,
        sensor_status=str(payload.get("sensor_status", ""))[:60] or None,
        laatste_melding=str(payload.get("laatste_melding", ""))[:300] or None,
    )
    return jsonify({"ok": True})


@app.route("/export/pakmomenten.csv")
@auth.login_vereist
def export_csv():
    """Alle pakmomenten als CSV, handig voor eigen analyse in Excel of Python."""
    uit = io.StringIO()
    schrijver = csv.writer(uit, delimiter=";")
    schrijver.writerow(["id", "datum", "tijd", "gram", "persoon", "foto"])
    for e in reversed(db.get_pakmomenten(limit=100000)):
        schrijver.writerow([e["id"], e["datum"], e["tijd"], e["gram"], e["persoon"], e["foto_bestandsnaam"]])
    naam = f"snackbox_pakmomenten_{datetime.now():%Y%m%d_%H%M}.csv"
    return Response(
        "﻿" + uit.getvalue(),  # BOM, zodat Excel de tekens goed leest
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={naam}"},
    )


@app.route("/api/data/wis", methods=["POST"])
@auth.login_vereist
def api_wis_data():
    """Verwijder alle pakmomenten en foto's. Moet bevestigd worden met het woord WISSEN."""
    payload = request.get_json(silent=True) or {}
    if payload.get("bevestiging") != "WISSEN":
        return jsonify({"ok": False, "error": "Typ WISSEN om te bevestigen"}), 400
    return jsonify({"ok": True, "verwijderd": db.delete_all_pakmomenten()})


if __name__ == "__main__":
    app.run(host=config.HOST, port=config.PORT, debug=False, use_reloader=False)
