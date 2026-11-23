"""Raspberry Pi backend: HX711 loadcell, Picamera2 en passieve buzzer.

De loadcell wordt gepolld (om de POLL_INTERVAL seconden). Bij een pakmoment gaat er een event
in een queue, een aparte thread pakt dat op en doet buzzer, foto en database. Zo blijft het
meten doorlopen tijdens het fotograferen.

Starten:
    export SNACKBOX_MODE=pi
    python3 app.py

Kalibreren (1 keer, daarna staat het in data/kalibratie.json):
    python3 scripts/test_hardware.py --kalibreer
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from datetime import datetime
from typing import Any

import config
import db
from sensors.base import SensorBackend
from sensors.detector import PakmomentDetector

logger = logging.getLogger(__name__)

STATUS_INTERVAL = 10.0  # seconden tussen 2 updates van het gewicht in de database


class PiHardwareBackend(SensorBackend):
    mode_name = "pi"

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._events: queue.Queue = queue.Queue()
        self._meet_thread: threading.Thread | None = None
        self._worker_thread: threading.Thread | None = None
        self._hx = None
        self._camera = None
        self._buzzer = None
        self._gpio = None

    def start(self) -> None:
        fouten = self._init_hardware()

        # de worker draait ook zonder loadcell, zodat de simulatie-knoppen werken
        self._worker_thread = threading.Thread(target=self._worker, daemon=True, name="snackbox-events")
        self._worker_thread.start()

        if self._hx is None:
            return

        if fouten:
            db.update_bak_status(sensor_status="hardware-fout", laatste_melding="; ".join(fouten))
        else:
            db.update_bak_status(sensor_status="pi-actief", laatste_melding="Raspberry Pi sensoren actief")

        self._meet_thread = threading.Thread(target=self._meet_loop, daemon=True, name="snackbox-loadcell")
        self._meet_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._events.put(None)
        for t in (self._meet_thread, self._worker_thread):
            if t is not None and t.is_alive():
                t.join(timeout=3.0)
        for onderdeel in (self._buzzer, self._camera):
            if onderdeel is not None:
                try:
                    onderdeel.sluit()
                except Exception:
                    pass
        if self._gpio is not None:
            try:
                self._gpio.cleanup()
            except Exception:
                pass

    def _init_hardware(self) -> list[str]:
        """Start camera, buzzer en loadcell los van elkaar. Geeft een lijst met fouten terug."""
        fouten: list[str] = []

        try:
            from sensors.camera import Camera
            self._camera = Camera(config.PHOTOS_DIR, config.PHOTO_SIZE)
            logger.info("Camera klaar in %.2f s", self._camera.opstarttijd)
        except Exception as exc:
            logger.exception("Camera starten mislukt")
            fouten.append(f"Camera: {exc}")

        try:
            from sensors.buzzer import Buzzer
            self._buzzer = Buzzer()
        except Exception as exc:
            logger.exception("Buzzer starten mislukt")
            fouten.append(f"Buzzer: {exc}")

        try:
            import RPi.GPIO as GPIO  # type: ignore
            from sensors.loadcell import HX711, laad_kalibratie

            self._gpio = GPIO
            hx = HX711()
            if not laad_kalibratie(hx):
                db.update_bak_status(
                    sensor_status="niet-gekalibreerd",
                    laatste_melding="Loadcell nog niet gekalibreerd: draai scripts/test_hardware.py --kalibreer",
                )
                logger.error("Geen kalibratie gevonden in %s", config.CALIBRATION_PATH)
                return fouten
            if hx.lees_ruw(timeout=2.0) is None:
                raise RuntimeError("geen reactie van de HX711, check de bedrading")
            self._hx = hx
        except Exception as exc:
            logger.exception("Loadcell starten mislukt")
            fouten.append(f"Loadcell: {exc}")
            db.update_bak_status(sensor_status="hardware-fout", laatste_melding="; ".join(fouten))

        return fouten

    def _lees_gewicht(self) -> float:
        return round(max(0.0, self._hx.gewicht(config.MEASURE_READINGS)), 1)

    # --- polling: het gewicht steeds opvragen ---

    def _meet_loop(self) -> None:
        start = self._lees_gewicht()
        detector = PakmomentDetector(start)
        db.update_bak_status(huidig_gewicht=start)
        laatste_update = time.monotonic()

        while not self._stop_event.is_set():
            try:
                gewicht = self._lees_gewicht()
                uitkomst = detector.verwerk(gewicht)

                if uitkomst is not None:
                    soort, gram = uitkomst
                    self._events.put({"soort": soort, "gram": gram, "gewicht": gewicht, "ts": datetime.now()})
                    laatste_update = time.monotonic()
                elif time.monotonic() - laatste_update >= STATUS_INTERVAL:
                    db.update_bak_status(huidig_gewicht=gewicht)
                    laatste_update = time.monotonic()
            except Exception:
                logger.exception("Fout in meetlus")
                self._stop_event.wait(1.0)
            self._stop_event.wait(config.POLL_INTERVAL)

    # --- event-driven: de worker slaapt tot er een event in de queue komt ---

    def _worker(self) -> None:
        while True:
            event = self._events.get()
            if event is None:
                break
            try:
                self._verwerk_event(event)
            except Exception:
                logger.exception("Fout bij verwerken van event %s", event.get("soort"))

    def _verwerk_event(self, event: dict[str, Any]) -> None:
        soort, gram, gewicht, ts = event["soort"], event["gram"], event["gewicht"], event["ts"]

        if soort == "pakmoment":
            self._pakmoment(gram, gewicht, ts)
        elif soort == "bijgevuld":
            db.update_bak_status(
                huidig_gewicht=gewicht,
                laatste_melding=f"Bak bijgevuld: +{gram:.1f}g, nieuw gewicht {gewicht:.1f}g",
            )
        elif soort == "hand":
            db.update_bak_status(
                huidig_gewicht=gewicht,
                laatste_melding=f"Hand in bak zonder afname, genegeerd ({ts.strftime('%H:%M:%S')})",
            )

    def _pakmoment(self, gram: float, gewicht: float | None, ts: datetime, persoon: str = "Onbekend") -> dict[str, Any]:
        """Buzzer starten, foto maken en opslaan in de database."""
        if self._buzzer is not None:
            self._buzzer.speel_async()

        if self._camera is None:
            db.update_bak_status(laatste_melding=f"Pakmoment -{gram:.1f}g, maar de camera werkt niet")
            return {"ok": False, "error": "camera niet beschikbaar"}

        try:
            filename, duur = self._camera.maak_foto(ts)
        except Exception as exc:
            logger.exception("Foto maken mislukt")
            db.update_bak_status(laatste_melding=f"Pakmoment -{gram:.1f}g, foto mislukt: {exc}")
            return {"ok": False, "error": str(exc)}

        if duur >= config.MAX_PHOTO_SECONDS:
            logger.warning("Foto duurde %.2f s (max %.1f s)", duur, config.MAX_PHOTO_SECONDS)

        event_id = db.log_pakmoment(gram=gram, foto_bestandsnaam=filename, timestamp=ts, persoon=persoon, is_demo=False)
        status = db.update_bak_status(
            huidig_gewicht=gewicht,
            laatste_melding=f"Pakmoment! -{gram:.1f}g ({ts.strftime('%H:%M:%S')})",
        )
        return {"ok": True, "type": "pakmoment", "event_id": event_id, "gram": gram,
                "foto_bestandsnaam": filename, "bak_status": status}

    # --- simulatie-knoppen in de UI ---

    def simulate_grab(self, gram: float | None = None, persoon: str = "Onbekend") -> dict[str, Any]:
        taken = round(float(gram or 20.0), 1)
        return self._pakmoment(taken, None, datetime.now(), persoon=persoon or "Onbekend")

    def simulate_hand_without_grab(self) -> dict[str, Any]:
        return {"ok": True, "type": "hand_zonder_pakken", "bak_status": db.get_bak_status()}

    def simulate_refill(self, gram: float = 150.0) -> dict[str, Any]:
        return {"ok": True, "type": "bijvullen", "bak_status": db.get_bak_status()}
