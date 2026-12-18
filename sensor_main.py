"""Startpunt voor de Raspberry Pi in modus 'sensor': meten en doorsturen, zonder eigen webserver.

Starten:
    SNACKBOX_MODE=sensor SNACKBOX_SERVER_URL=http://<ip-van-de-server>:5000 python3 sensor_main.py
"""

from __future__ import annotations

import logging
import signal
import threading

import auth
import config
import db
import settings
from sensors import create_sensor_backend
from sensors.sync import Synchronizer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main() -> None:
    if config.MODE != "sensor":
        raise SystemExit("Zet SNACKBOX_MODE=sensor om sensor_main.py te gebruiken.")
    if not config.SERVER_URL:
        raise SystemExit("Zet SNACKBOX_SERVER_URL, bijvoorbeeld http://192.168.1.11")
    if not auth.gedeelde_sleutel():
        raise SystemExit("Geen gedeelde sleutel. Haal hem op de server op met 'python3 scripts/shared_key.py' "
                         "en zet hem hier met 'python3 scripts/shared_key.py --zet <sleutel>'.")

    settings.laad()
    db.init_db()

    backend = create_sensor_backend()
    backend.start()
    sync = Synchronizer()
    sync.start()

    stoppen = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stoppen.set())
    stoppen.wait()

    sync.stop()
    backend.stop()


if __name__ == "__main__":
    main()
