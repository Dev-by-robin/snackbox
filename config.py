"""Centrale configuratie voor de Snackbox (Raspberry Pi & Demo-modus)."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("SNACKBOX_DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.environ.get("SNACKBOX_DB_PATH", DATA_DIR / "snackbox.db"))
PHOTOS_DIR = Path(os.environ.get("SNACKBOX_PHOTOS_DIR", BASE_DIR / "static" / "photos"))

# 'demo' voor testen/presenteren zonder hardware, 'pi' voor echte sensoren op de Raspberry Pi
SENSOR_MODE = os.environ.get("SNACKBOX_MODE", "demo").lower()

# Meetlogica (conform US1 & US8 in PvE / Sprintplanning)
MIN_GRAB_GRAMS = 5.0          # Minimale afname in grammen om als pakmoment te tellen
STABILIZATION_SECONDS = 1.5   # Tijd dat gewicht stabiel moet blijven nadat hand weg is
BOWL_CAPACITY_GRAMS = 500.0   # Standaard gevulde bak voor percentage-weergave

# Raspberry Pi GPIO-pinnen (pas aan op basis van jullie circuit diagram DP-P07)
HX711_DOUT_PIN = int(os.environ.get("HX711_DOUT_PIN", "5"))
HX711_PD_SCK_PIN = int(os.environ.get("HX711_PD_SCK_PIN", "6"))
HX711_CALIBRATION_FACTOR = float(os.environ.get("HX711_CAL_FACTOR", "1.0"))
BUZZER_PIN = int(os.environ.get("BUZZER_PIN", "18"))  # PWM-geschikte pin voor passive buzzer

# Webserver instellingen (NFR 5: alleen lokaal netwerk)
HOST = os.environ.get("SNACKBOX_HOST", "0.0.0.0")
PORT = int(os.environ.get("SNACKBOX_PORT", "5000"))
