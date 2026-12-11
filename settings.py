"""Instellingen van de Snackbox die je op het dashboard kunt aanpassen.

De waarden staan in data/instellingen.json en overschrijven de standaardwaarden uit config.py.
Alles wat hier staat wordt direct toegepast, zonder herstart van de service.
Pin-nummers en cameraformaat horen hier bewust niet bij: die vragen een herstart (zie config.py).
"""

from __future__ import annotations

import json
import threading
from typing import Any

import config

SETTINGS_PATH = config.DATA_DIR / "instellingen.json"

# Standaardwaarden zoals ze in config.py staan, om te kunnen resetten
_STANDAARD = {
    "MIN_GRAB_GRAMS": config.MIN_GRAB_GRAMS,
    "STABILIZATION_SECONDS": config.STABILIZATION_SECONDS,
    "STABLE_MARGIN_GRAMS": config.STABLE_MARGIN_GRAMS,
    "BUZZER_ENABLED": True,
    "BUZZER_SECONDS": config.BUZZER_SECONDS,
    "BUZZER_VOLUME": 100,
    "BUZZER_FREQ_LOW": config.BUZZER_FREQ_LOW,
    "BUZZER_FREQ_HIGH": config.BUZZER_FREQ_HIGH,
    "BOWL_CAPACITY_GRAMS": config.BOWL_CAPACITY_GRAMS,
    "REFRESH_SECONDS": config.REFRESH_SECONDS,
    "BOX_NAME": "Mijn Snackbox",
}

# key, groep, label, type, min, max, stap, eenheid, uitleg
DEFINITIES: list[dict[str, Any]] = [
    {"key": "MIN_GRAB_GRAMS", "groep": "Detectie", "label": "Minimale afname", "type": "number",
     "min": 1, "max": 100, "step": 0.5, "unit": "g",
     "help": "Pas vanaf dit gewicht telt het als pakmoment. Te laag: een tik tegen de bak geeft een foto. Te hoog: een klein snoepje wordt gemist."},
    {"key": "STABILIZATION_SECONDS", "groep": "Detectie", "label": "Stabiliseertijd", "type": "number",
     "min": 0.5, "max": 10, "step": 0.1, "unit": "s",
     "help": "Hoe lang het gewicht stil moet blijven nadat de hand uit de bak is, voordat de pakmoment wordt vastgelegd."},
    {"key": "STABLE_MARGIN_GRAMS", "groep": "Detectie", "label": "Stabiliteitsmarge", "type": "number",
     "min": 0.1, "max": 5, "step": 0.1, "unit": "g",
     "help": "Zoveel mag het gewicht schommelen en toch als stil gelden. Verhoog dit als de bak op een wiebelig tafeltje staat."},

    {"key": "BUZZER_ENABLED", "groep": "Geluid", "label": "Buzzer aan", "type": "bool",
     "help": "Zet het geluid bij een pakmoment uit, bijvoorbeeld 's avonds of als er iemand aan het werk of slapen is."},
    {"key": "BUZZER_SECONDS", "groep": "Geluid", "label": "Duur geluid", "type": "number",
     "min": 0.5, "max": 10, "step": 0.5, "unit": "s", "help": "Hoe lang de buzzer klinkt."},
    {"key": "BUZZER_VOLUME", "groep": "Geluid", "label": "Volume", "type": "number",
     "min": 10, "max": 100, "step": 5, "unit": "%",
     "help": "Bij een passieve buzzer regelt de PWM duty cycle het volume (100% = 50% duty cycle)."},
    {"key": "BUZZER_FREQ_LOW", "groep": "Geluid", "label": "Lage toon", "type": "number",
     "min": 200, "max": 5000, "step": 100, "unit": "Hz", "help": "Eerste toon van het wisselende alarm."},
    {"key": "BUZZER_FREQ_HIGH", "groep": "Geluid", "label": "Hoge toon", "type": "number",
     "min": 200, "max": 5000, "step": 100, "unit": "Hz", "help": "Tweede toon van het wisselende alarm."},

    {"key": "BOWL_CAPACITY_GRAMS", "groep": "Snackbak", "label": "Gewicht van een volle bak", "type": "number",
     "min": 50, "max": 5000, "step": 10, "unit": "g",
     "help": "Hiermee wordt het vulpercentage op het dashboard berekend. Weeg een volle bak en vul dat gewicht hier in."},

    {"key": "BOX_NAME", "groep": "Dashboard", "label": "Naam van de box", "type": "text", "max_len": 30,
     "help": "Staat onder 'Snackbox' in de kop, bijvoorbeeld de naam van je huis, kantoor of kamer."},
    {"key": "REFRESH_SECONDS", "groep": "Dashboard", "label": "Verversen", "type": "number",
     "min": 1, "max": 60, "step": 1, "unit": "s",
     "help": "Hoe vaak het dashboard nieuwe gegevens ophaalt. Geldt na het herladen van de pagina."},
]

_DEF_PER_KEY = {d["key"]: d for d in DEFINITIES}
_lock = threading.Lock()


def _schoon(d: dict[str, Any], waarde: Any) -> Any:
    """Zet een ingevoerde waarde om naar het juiste type en houd hem binnen min/max."""
    if d["type"] == "bool":
        if isinstance(waarde, str):
            return waarde.strip().lower() in ("1", "true", "aan", "on")
        return bool(waarde)
    if d["type"] == "text":
        tekst = str(waarde).strip()[: d.get("max_len", 30)]
        return tekst or _STANDAARD[d["key"]]
    getal = float(waarde)
    getal = max(d["min"], min(d["max"], getal))
    if float(d["step"]).is_integer() and float(d["min"]).is_integer():
        return int(round(getal))
    return round(getal, 2)


def _toepassen(waarden: dict[str, Any]) -> None:
    """Zet de waarden in het config-module, zodat detector en buzzer ze direct gebruiken."""
    for key, waarde in waarden.items():
        setattr(config, key, waarde)
    # de hoge toon moet hoger zijn dan de lage, anders is het geen sirene
    if config.BUZZER_FREQ_HIGH <= config.BUZZER_FREQ_LOW:
        config.BUZZER_FREQ_HIGH = config.BUZZER_FREQ_LOW + 100


def _opgeslagen() -> dict[str, Any]:
    try:
        with open(SETTINGS_PATH) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def laad() -> dict[str, Any]:
    """Lees het bestand en pas het toe. Aanroepen bij het opstarten van de app."""
    with _lock:
        waarden = dict(_STANDAARD)
        for key, waarde in _opgeslagen().items():
            if key in _DEF_PER_KEY:
                try:
                    waarden[key] = _schoon(_DEF_PER_KEY[key], waarde)
                except (TypeError, ValueError):
                    pass
        _toepassen(waarden)
        return waarden


def huidig() -> dict[str, Any]:
    return {d["key"]: getattr(config, d["key"], _STANDAARD[d["key"]]) for d in DEFINITIES}


def sla_op(nieuw: dict[str, Any]) -> dict[str, Any]:
    """Valideer, pas toe en schrijf weg. Onbekende sleutels worden genegeerd."""
    with _lock:
        waarden = huidig()
        for key, waarde in nieuw.items():
            if key not in _DEF_PER_KEY:
                continue
            try:
                waarden[key] = _schoon(_DEF_PER_KEY[key], waarde)
            except (TypeError, ValueError):
                raise ValueError(f"Ongeldige waarde voor {_DEF_PER_KEY[key]['label']}")
        _toepassen(waarden)
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_PATH.with_suffix(".tmp")
        with open(tmp, "w") as f:
            json.dump(huidig(), f, indent=2)
        tmp.replace(SETTINGS_PATH)  # in 1 keer vervangen, geen half bestand bij stroomuitval
        return huidig()


def reset() -> dict[str, Any]:
    with _lock:
        _toepassen(dict(_STANDAARD))
        try:
            SETTINGS_PATH.unlink()
        except FileNotFoundError:
            pass
        return huidig()
