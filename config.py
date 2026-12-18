"""Centrale configuratie voor de Snackbox (Raspberry Pi)."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Werkingsmodus:
#   standalone  alles op 1 machine (sensoren + dashboard), zoals voorheen. Standaard.
#   dashboard   alleen webserver, zonder sensoren. Ontvangt data van de Pi (server).
#   sensor      alleen sensoren, zonder webserver. Stuurt data naar de server (Pi, via sensor_main.py).
MODE = os.environ.get("SNACKBOX_MODE", "standalone").strip().lower()
if MODE not in ("standalone", "dashboard", "sensor"):
    raise ValueError(f"SNACKBOX_MODE moet standalone, dashboard of sensor zijn, niet {MODE!r}")

# Alleen voor modus 'sensor': waar de Pi zijn data naartoe stuurt, bijv. http://192.168.1.11:5000
SERVER_URL = os.environ.get("SNACKBOX_SERVER_URL", "").strip().rstrip("/")
SYNC_INTERVAL = float(os.environ.get("SNACKBOX_SYNC_INTERVAL", "5"))      # seconden tussen sync-rondes
STATUS_HEARTBEAT = float(os.environ.get("SNACKBOX_STATUS_HEARTBEAT", "30"))  # status minstens zo vaak sturen
SYNC_TIMEOUT = float(os.environ.get("SNACKBOX_SYNC_TIMEOUT", "10"))        # seconden per HTTP-verzoek

# Maximale uploadgrootte van een foto op de server (modus 'dashboard')
MAX_UPLOAD_BYTES = int(os.environ.get("SNACKBOX_MAX_UPLOAD_MB", "10")) * 1024 * 1024
DATA_DIR = Path(os.environ.get("SNACKBOX_DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.environ.get("SNACKBOX_DB_PATH", DATA_DIR / "snackbox.db"))
PHOTOS_DIR = Path(os.environ.get("SNACKBOX_PHOTOS_DIR", BASE_DIR / "static" / "photos"))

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

# Beheerderslogin voor de instellingen (zie auth.py). Wachtwoord instellen: python scripts/set_password.py
ADMIN_PASSWORD_FILE = Path(os.environ.get("SNACKBOX_ADMIN_PASSWORD_FILE", DATA_DIR / "admin_password"))
SECRET_KEY_FILE = Path(os.environ.get("SNACKBOX_SECRET_KEY_FILE", DATA_DIR / "secret_key"))
SESSION_HOURS = float(os.environ.get("SNACKBOX_SESSION_HOURS", "12"))
# Alleen aanzetten als het dashboard via https bereikbaar is, anders stuurt de browser de cookie niet mee
COOKIE_SECURE = os.environ.get("SNACKBOX_COOKIE_SECURE", "0") == "1"

# Gedeelde sleutel tussen Pi (sensor) en server (dashboard), op beide machines gelijk.
# Maken/tonen: python scripts/shared_key.py   (of zet SNACKBOX_SHARED_KEY)
SHARED_KEY_FILE = Path(os.environ.get("SNACKBOX_SHARED_KEY_FILE", DATA_DIR / "shared_key"))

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
