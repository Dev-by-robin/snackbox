"""Raspberry Pi hardware-backend voor HX711 loadcell, Picamera2 en passive buzzer.

Gebruik:
    export SNACKBOX_MODE=pi
    python3 app.py

Pas de GPIO-pinnen en kalibratiefactor aan in config.py of via environment variables.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from typing import Any

import config
import db
from sensors.base import SensorBackend

logger = logging.getLogger(__name__)


class PiHardwareBackend(SensorBackend):
    """Leest continu de HX711 uit en stuurt buzzer + camera aan bij een pakmoment."""

    mode_name = "pi"

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._baseline_weight: float | None = None
        self._hx711 = None
        self._camera = None
        self._gpio = None

    def start(self) -> None:
        try:
            self._init_hardware()
        except Exception as exc:
            logger.exception("Hardware-initialisatie mislukt: %s", exc)
            db.update_bak_status(
                sensor_status="hardware-fout",
                laatste_melding=f"Pi-hardware fout: {exc}",
            )
            return

        db.update_bak_status(
            sensor_status="pi-actief",
            laatste_melding="Raspberry Pi sensoren actief",
        )
        self._thread = threading.Thread(target=self._poll_loop, daemon=True, name="snackbox-hx711")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        if self._camera is not None:
            try:
                self._camera.stop()
            except Exception:
                pass
        if self._gpio is not None:
            try:
                self._gpio.cleanup()
            except Exception:
                pass

    def _init_hardware(self) -> None:
        """Initialiseer GPIO (buzzer), HX711 (loadcell) en Picamera2."""
        import RPi.GPIO as GPIO  # type: ignore
        from hx711 import HX711  # type: ignore
        from picamera2 import Picamera2  # type: ignore

        GPIO.setmode(GPIO.BCM)
        GPIO.setup(config.BUZZER_PIN, GPIO.OUT)
        self._gpio = GPIO

        hx = HX711(dout_pin=config.HX711_DOUT_PIN, pd_sck_pin=config.HX711_PD_SCK_PIN)
        hx.zero()
        hx.set_scale_ratio(config.HX711_CALIBRATION_FACTOR)
        self._hx711 = hx

        cam = Picamera2()
        cam_config = cam.create_still_configuration(main={"size": (1280, 720)})
        cam.configure(cam_config)
        cam.start()
        self._camera = cam

        self._baseline_weight = self._read_weight_grams()
        db.update_bak_status(huidig_gewicht=self._baseline_weight)

    def _read_weight_grams(self) -> float:
        """Lees gemiddelde van een paar metingen uit om ruis te dempen."""
        if self._hx711 is None:
            return 0.0
        val = self._hx711.get_weight_mean(readings=5)
        return round(max(0.0, float(val)), 1)

    def _play_buzzer_async(self) -> None:
        """Speel alarmtoon af op passive buzzer zonder de foto of meting te blokkeren (US4)."""
        def _buzz() -> None:
            if self._gpio is None:
                return
            pwm = self._gpio.PWM(config.BUZZER_PIN, 880)
            try:
                pwm.start(50)
                time.sleep(0.18)
                pwm.ChangeFrequency(660)
                time.sleep(0.18)
                pwm.ChangeFrequency(990)
                time.sleep(0.28)
            finally:
                pwm.stop()

        threading.Thread(target=_buzz, daemon=True).start()

    def _capture_photo(self, ts: datetime) -> str:
        """Maak foto via Picamera2 en sla op met datum + tijd in bestandsnaam (US3)."""
        config.PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
        filename = f"pak_{ts.strftime('%Y%m%d_%H%M%S')}.jpg"
        target = config.PHOTOS_DIR / filename
        if self._camera is not None:
            self._camera.capture_file(str(target))
        return filename

    def _poll_loop(self) -> None:
        """US1 state-machine: detecteert afname >= 5g na 1,5s stabilisatie; negeert hand of bijvullen."""
        while not self._stop_event.is_set():
            try:
                current = self._read_weight_grams()
                if self._baseline_weight is None:
                    self._baseline_weight = current

                diff = self._baseline_weight - current

                # Bijvullen: gewicht gaat merkbaar omhoog -> nieuw basisgewicht zonder melding
                if diff <= -config.MIN_GRAB_GRAMS:
                    self._baseline_weight = current
                    db.update_bak_status(
                        huidig_gewicht=current,
                        laatste_melding=f"Bak bijgevuld: nieuw gewicht {current:.1f}g",
                    )

                # Mogelijk pakmoment -> wacht 1,5s stabilisatie (US1)
                elif diff >= config.MIN_GRAB_GRAMS:
                    time.sleep(config.STABILIZATION_SECONDS)
                    settled = self._read_weight_grams()
                    final_diff = round(self._baseline_weight - settled, 1)

                    if final_diff >= config.MIN_GRAB_GRAMS:
                        ts = datetime.now()
                        self._play_buzzer_async()
                        filename = self._capture_photo(ts)
                        db.log_pakmoment(
                            gram=final_diff,
                            foto_bestandsnaam=filename,
                            timestamp=ts,
                            is_demo=False,
                        )
                        self._baseline_weight = settled
                        db.update_bak_status(
                            huidig_gewicht=settled,
                            laatste_melding=f"Pakmoment! -{final_diff:.1f}g ({ts.strftime('%H:%M:%S')})",
                        )
                    else:
                        # Hand was in de bak zonder iets te pakken
                        db.update_bak_status(
                            huidig_gewicht=settled,
                            laatste_melding="Hand in bak zonder afname — genegeerd",
                        )

                time.sleep(0.25)
            except Exception as exc:
                logger.exception("Fout in sensorlus: %s", exc)
                time.sleep(1.0)

    # Onderstaande simulatie-methoden blijven beschikbaar voor snelle tests via de UI
    def simulate_grab(self, gram: float | None = None, persoon: str = "Onbekend") -> dict[str, Any]:
        ts = datetime.now()
        taken = round(float(gram or 20.0), 1)
        self._play_buzzer_async()
        filename = self._capture_photo(ts)
        event_id = db.log_pakmoment(gram=taken, foto_bestandsnaam=filename, timestamp=ts, persoon=persoon, is_demo=False)
        status = db.update_bak_status(laatste_melding=f"Handmatige testfoto: -{taken:.1f}g")
        return {"ok": True, "type": "pakmoment", "event_id": event_id, "gram": taken, "bak_status": status}

    def simulate_hand_without_grab(self) -> dict[str, Any]:
        return {"ok": True, "type": "hand_zonder_pakken", "bak_status": db.get_bak_status()}

    def simulate_refill(self, gram: float = 150.0) -> dict[str, Any]:
        return {"ok": True, "type": "bijvullen", "bak_status": db.get_bak_status()}
