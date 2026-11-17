"""Demo- en simulatie-backend voor ontwikkeling op laptop of demo zonder hardware."""

from __future__ import annotations

import random
from datetime import datetime
from typing import Any

import config
import db
import demo_data
from sensors.base import SensorBackend


class MockSensorBackend(SensorBackend):
    """Simuleert de HX711-loadcell, Raspberry Pi Camera en passive buzzer."""

    mode_name = "demo"

    def start(self) -> None:
        db.update_bak_status(sensor_status="demo-actief")

    def stop(self) -> None:
        pass

    def simulate_grab(self, gram: float | None = None, persoon: str = "Onbekend") -> dict[str, Any]:
        status = db.get_bak_status()
        current_weight = status["huidig_gewicht"]

        if current_weight < config.MIN_GRAB_GRAMS:
            # Vul bak virtueel bij als hij leeg is zodat demo altijd werkt
            current_weight = config.BOWL_CAPACITY_GRAMS

        taken = round(float(gram if gram is not None else random.uniform(12.0, 44.0)), 1)
        taken = max(config.MIN_GRAB_GRAMS, min(taken, current_weight))
        new_weight = round(max(0.0, current_weight - taken), 1)

        ts = datetime.now()
        filename = f"snap_{ts.strftime('%Y%m%d_%H%M%S')}_{random.randint(100,999)}.svg"
        chosen_person = persoon if persoon else random.choice(["Onbekend", "Ivar", "Robin"])
        demo_data.create_demo_snapshot(filename, taken, ts, persoon=chosen_person)

        event_id = db.log_pakmoment(
            gram=taken,
            foto_bestandsnaam=filename,
            timestamp=ts,
            persoon=chosen_person,
            is_demo=True,
        )
        new_status = db.update_bak_status(
            huidig_gewicht=new_weight,
            sensor_status="demo-actief",
            laatste_melding=f"BEEP! Pakmoment geregistreerd: -{taken:.1f}g ({ts.strftime('%H:%M:%S')})",
        )
        return {
            "ok": True,
            "type": "pakmoment",
            "event_id": event_id,
            "gram": taken,
            "foto_bestandsnaam": filename,
            "bak_status": new_status,
        }

    def simulate_hand_without_grab(self) -> dict[str, Any]:
        status = db.get_bak_status()
        ts = datetime.now().strftime("%H:%M:%S")
        new_status = db.update_bak_status(
            huidig_gewicht=status["huidig_gewicht"],
            sensor_status="demo-actief",
            laatste_melding=f"Hand in bak gedetecteerd zonder afname (< 5g na 1,5s) — genegeerd ({ts})",
        )
        return {
            "ok": True,
            "type": "hand_zonder_pakken",
            "melding": "Geen pakmoment opgeslagen (US1)",
            "bak_status": new_status,
        }

    def simulate_refill(self, gram: float = 150.0) -> dict[str, Any]:
        status = db.get_bak_status()
        added = round(float(gram), 1)
        new_weight = min(config.BOWL_CAPACITY_GRAMS, round(status["huidig_gewicht"] + added, 1))
        ts = datetime.now().strftime("%H:%M:%S")
        new_status = db.update_bak_status(
            huidig_gewicht=new_weight,
            sensor_status="demo-actief",
            laatste_melding=f"Bak bijgevuld (+{added:.0f}g) — nieuw basisgewicht ingesteld ({ts})",
        )
        return {
            "ok": True,
            "type": "bijvullen",
            "nieuw_gewicht": new_weight,
            "bak_status": new_status,
        }
