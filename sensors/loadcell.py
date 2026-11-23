"""HX711 loadcell, uitgelezen via RPi.GPIO (4 loadcells op 1 HX711, kanaal A)."""

from __future__ import annotations

import json
import statistics
import time

import RPi.GPIO as GPIO  # type: ignore

import config

AANTAL_METINGEN = 10  # ruwe metingen per waarde bij tarreren en kalibreren


class HX711:
    def __init__(self, dt_pin: int = config.HX711_DOUT_PIN, sck_pin: int = config.HX711_PD_SCK_PIN) -> None:
        self.dt = dt_pin
        self.sck = sck_pin
        self.offset = 0.0
        self.factor = 1.0  # ruwe waarde per gram

        GPIO.setmode(GPIO.BCM)
        GPIO.setup(self.sck, GPIO.OUT)
        GPIO.setup(self.dt, GPIO.IN)
        GPIO.output(self.sck, False)

    def klaar(self) -> bool:
        # DT gaat laag als er een nieuwe meting klaarstaat
        return GPIO.input(self.dt) == 0

    def lees_ruw(self, timeout: float = 1.0):
        """1 ruwe meting. Geeft None bij een time-out of leesfout."""
        start = time.time()
        while not self.klaar():
            if time.time() - start > timeout:
                return None
            time.sleep(0.001)

        waarde = 0
        for _ in range(24):
            GPIO.output(self.sck, True)
            GPIO.output(self.sck, False)
            waarde = (waarde << 1) | GPIO.input(self.dt)

        # 25e puls: kanaal A, gain 128
        GPIO.output(self.sck, True)
        GPIO.output(self.sck, False)

        # 0xFFFFFF en 0 zijn leesfouten (SCK stond te lang hoog), die gooien we weg
        if waarde == 0xFFFFFF or waarde == 0x000000:
            return None

        # 24 bit two's complement
        if waarde & 0x800000:
            waarde -= 0x1000000
        return waarde

    def lees_gemiddeld(self, aantal: int = AANTAL_METINGEN) -> float:
        """Mediaan van meerdere metingen, uitschieters vallen weg."""
        metingen = []
        pogingen = 0
        while len(metingen) < aantal and pogingen < aantal * 3:
            pogingen += 1
            m = self.lees_ruw()
            if m is not None:
                metingen.append(m)
        if not metingen:
            raise RuntimeError("Geen meting van de HX711 ontvangen. Check de bedrading (DT/SCK/VCC/GND).")

        # uitschieters filteren
        med = statistics.median(metingen)
        mad = statistics.median([abs(m - med) for m in metingen])
        grens = max(mad * 5, 2000)
        schoon = [m for m in metingen if abs(m - med) <= grens]
        return statistics.median(schoon) if schoon else med

    def tarreer(self) -> None:
        self.offset = self.lees_gemiddeld(AANTAL_METINGEN * 2)

    def kalibreer(self, bekend_gewicht_gram: float) -> None:
        ruw = self.lees_gemiddeld(AANTAL_METINGEN * 2)
        verschil = ruw - self.offset
        if verschil == 0:
            raise RuntimeError("Geen verschil gemeten. Staat het gewicht echt op de loadcell?")
        self.factor = verschil / bekend_gewicht_gram

    def gewicht(self, aantal: int = AANTAL_METINGEN) -> float:
        return (self.lees_gemiddeld(aantal) - self.offset) / self.factor

    def sluit(self) -> None:
        GPIO.cleanup([self.dt, self.sck])


def sla_kalibratie_op(hx: HX711) -> None:
    config.CALIBRATION_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(config.CALIBRATION_PATH, "w") as f:
        json.dump({"offset": hx.offset, "factor": hx.factor}, f)


def laad_kalibratie(hx: HX711) -> bool:
    if not config.CALIBRATION_PATH.exists():
        return False
    with open(config.CALIBRATION_PATH) as f:
        data = json.load(f)
    hx.offset = data["offset"]
    hx.factor = data["factor"]
    return True
