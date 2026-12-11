"""Flask webserver voor het Snackbox Dashboard & Hall of Shame (Raspberry Pi)."""

from __future__ import annotations

import atexit
import csv
import io
from datetime import datetime

from flask import Flask, Response, jsonify, render_template, request

import config
import db
import settings
from sensors import create_sensor_backend

app = Flask(__name__)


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


@app.route("/instellingen")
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
    )


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    if request.method == "GET":
        return jsonify({"settings": settings.huidig()})
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify({"ok": True, "settings": settings.sla_op(payload)})
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.route("/api/settings/reset", methods=["POST"])
def api_settings_reset():
    return jsonify({"ok": True, "settings": settings.reset()})


@app.route("/api/settings/test-buzzer", methods=["POST"])
def api_test_buzzer():
    test = getattr(sensor_backend, "test_buzzer", None)
    ok = bool(test and test())
    return jsonify({"ok": ok, "error": None if ok else "Geen buzzer beschikbaar"}), (200 if ok else 503)


@app.route("/export/pakmomenten.csv")
def export_csv():
    """Alle pakmomenten als CSV, handig voor analyse (bijvoorbeeld in de datascience-workshop)."""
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
def api_wis_data():
    """Verwijder alle pakmomenten en foto's. Moet bevestigd worden met het woord WISSEN."""
    payload = request.get_json(silent=True) or {}
    if payload.get("bevestiging") != "WISSEN":
        return jsonify({"ok": False, "error": "Typ WISSEN om te bevestigen"}), 400
    return jsonify({"ok": True, "verwijderd": db.delete_all_pakmomenten()})


if __name__ == "__main__":
    app.run(host=config.HOST, port=config.PORT, debug=False, use_reloader=False)
