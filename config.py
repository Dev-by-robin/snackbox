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
STABLE_MARGIN_GRAMS = 1.0     # Zo weinig mag het gewicht verschillen om als stabiel te tellen
POLL_INTERVAL = 0.1           # Seconden tussen 2 metingen van de loadcell (polling)
MEASURE_READINGS = 3          # Ruwe HX711-metingen per gewichtswaarde
BOWL_CAPACITY_GRAMS = 500.0   # Standaard gevulde bak voor percentage-weergave

# Raspberry Pi GPIO-pinnen (pas aan op basis van jullie circuit diagram DP-P07)
HX711_DOUT_PIN = int(os.environ.get("HX711_DOUT_PIN", "5"))
HX711_PD_SCK_PIN = int(os.environ.get("HX711_PD_SCK_PIN", "6"))
BUZZER_PIN = int(os.environ.get("BUZZER_PIN", "18"))  # PWM-geschikte pin voor passive buzzer

# Kalibratie van de loadcell (wordt gemaakt met scripts/test_hardware.py --kalibreer)
CALIBRATION_PATH = Path(os.environ.get("SNACKBOX_CAL_PATH", DATA_DIR / "kalibratie.json"))

# Buzzer: wisselt tussen 2 tonen
BUZZER_FREQ_LOW = 2000        # Hz
BUZZER_FREQ_HIGH = 3000       # Hz
BUZZER_SWITCH_SECONDS = 0.5   # Seconden per toon
BUZZER_SECONDS = 3.0          # Seconden geluid bij een pakmoment


def _photo_size(waarde: str):
    """'1640x1232' -> (1640, 1232). 'max' of leeg = volle sensorresolutie."""
    if not waarde or waarde.lower() == "max":
        return None
    breedte, hoogte = waarde.lower().split("x")
    return int(breedte), int(hoogte)


# Camera: 1920x1080 gebruikt een uitgesneden sensormodus (ingezoomd). 1640x1232 is het volledige
# beeld van Camera Module v2. Andere modellen: v1 1296x972, v3 2304x1296, HQ 2028x1520.
PHOTO_SIZE = _photo_size(os.environ.get("SNACKBOX_PHOTO_SIZE", "1640x1232"))
MAX_PHOTO_SECONDS = 2.0       # Een foto moet binnen 2 seconden klaar zijn (US3)

# Dashboard ververst zichzelf zo vaak (seconden)
REFRESH_SECONDS = float(os.environ.get("SNACKBOX_REFRESH_SECONDS", "2"))

# Webserver instellingen (NFR 5: alleen lokaal netwerk)
HOST = os.environ.get("SNACKBOX_HOST", "0.0.0.0")
PORT = int(os.environ.get("SNACKBOX_PORT", "5000"))
