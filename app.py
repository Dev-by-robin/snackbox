"""Flask webserver voor het Snackbox Dashboard & Hall of Shame (Raspberry Pi & Demo)."""

from __future__ import annotations

import atexit
from flask import Flask, jsonify, render_template, request

import config
import db
import demo_data
from sensors import create_sensor_backend

app = Flask(__name__)


@app.context_processor
def inject_refresh():
    return {"refresh_seconds": config.REFRESH_SECONDS}

# Initialiseer database & optionele demo-data bij opstarten
db.init_db()
if config.SENSOR_MODE == "demo":
    demo_data.seed_if_empty()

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
        sensor_mode=config.SENSOR_MODE,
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
        sensor_mode=config.SENSOR_MODE,
    )


@app.route("/api/stats")
def api_stats():
    """Live data-endpoint voor automatische verversing (< 1 minuut eis US5/US6)."""
    return jsonify(
        {
            "stats": db.get_dashboard_stats(),
            "bak_status": db.get_bak_status(),
            "recent_events": db.get_pakmomenten(limit=8),
            "sensor_mode": config.SENSOR_MODE,
        }
    )


@app.route("/api/events")
def api_events():
    """Haal alle pakmomenten op als JSON."""
    persoon = request.args.get("persoon", "alle")
    limit = min(int(request.args.get("limit", 100)), 250)
    return jsonify({"events": db.get_pakmomenten(limit=limit, persoon=persoon)})


@app.route("/api/simulate/grab", methods=["POST"])
def api_simulate_grab():
    """Simuleer een geldig pakmoment (gewichtsafname >= 5g + foto + buzzer)."""
    payload = request.get_json(silent=True) or {}
    gram = payload.get("gram")
    persoon = payload.get("persoon", "")
    result = sensor_backend.simulate_grab(gram=gram, persoon=persoon)
    return jsonify(result)


@app.route("/api/simulate/hand", methods=["POST"])
def api_simulate_hand():
    """Simuleer een hand in de bak zonder iets te pakken (US1)."""
    return jsonify(sensor_backend.simulate_hand_without_grab())


@app.route("/api/simulate/refill", methods=["POST"])
def api_simulate_refill():
    """Simuleer het bijvullen van de snackbak (US1)."""
    payload = request.get_json(silent=True) or {}
    gram = float(payload.get("gram", 150.0))
    return jsonify(sensor_backend.simulate_refill(gram=gram))


@app.route("/api/events/<int:event_id>/tag", methods=["POST"])
def api_tag_event(event_id: int):
    """Tag handmatig wie er op de foto staat (US7 fallback)."""
    payload = request.get_json(silent=True) or {}
    persoon = str(payload.get("persoon", "Onbekend"))
    updated = db.tag_persoon(event_id, persoon)
    return jsonify({"ok": updated, "event_id": event_id, "persoon": persoon.strip() or "Onbekend"})


@app.route("/api/demo/clear", methods=["POST"])
def api_clear_demo():
    """Verwijder alle demo-records uit SQLite."""
    deleted = db.clear_demo_data()
    return jsonify({"ok": True, "deleted": deleted})


if __name__ == "__main__":
    app.run(host=config.HOST, port=config.PORT, debug=(config.SENSOR_MODE == "demo"), use_reloader=False)
