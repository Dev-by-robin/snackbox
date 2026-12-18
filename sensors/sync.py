"""Pi -> server: pakmomenten en bakstatus doorsturen naar het dashboard (modus 'sensor').

Pakmomenten staan eerst in de lokale database van de Pi en worden daarna verstuurd. Is de server of het
wifi weg, dan blijft alles lokaal staan en wordt het later alsnog verstuurd, in de juiste volgorde.
"""

from __future__ import annotations

import logging
import threading
import time

import requests

import config
import db

logger = logging.getLogger(__name__)

MAX_WACHT = 60.0  # seconden, bovengrens van de wachttijd na mislukte pogingen


class Synchronizer(threading.Thread):
    def __init__(self) -> None:
        super().__init__(daemon=True, name="snackbox-sync")
        self._stop_event = threading.Event()
        self._sessie = requests.Session()
        self._laatste_status: tuple | None = None
        self._laatste_status_tijd = 0.0

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        wacht = config.SYNC_INTERVAL
        while not self._stop_event.is_set():
            try:
                self._stuur_pakmomenten()
                self._stuur_status()
                wacht = config.SYNC_INTERVAL
            except requests.RequestException as exc:
                wacht = min(wacht * 2, MAX_WACHT)
                logger.warning("Server niet bereikbaar (%s), opnieuw over %.0f s", exc, wacht)
            except Exception:
                logger.exception("Onverwachte fout in sync")
                wacht = min(wacht * 2, MAX_WACHT)
            self._stop_event.wait(wacht)

    def _stuur_pakmomenten(self) -> None:
        for rij in db.get_unsynced(limit=20):
            data = {
                "bron_id": rij["bron_id"],
                "gram": rij["gram"],
                "timestamp": rij["timestamp"],
                "persoon": rij["persoon"],
                "foto_bestandsnaam": rij["foto_bestandsnaam"],
            }
            pad = config.PHOTOS_DIR / rij["foto_bestandsnaam"]
            if pad.exists():
                with open(pad, "rb") as f:
                    antwoord = self._post("/api/ingest/pakmoment", data=data,
                                          files={"foto": (rij["foto_bestandsnaam"], f, "image/jpeg")})
            else:
                logger.warning("Foto %s ontbreekt, pakmoment wordt zonder foto verstuurd", pad)
                antwoord = self._post("/api/ingest/pakmoment", data=data)

            if antwoord.ok:
                db.mark_synced(rij["id"])
            elif antwoord.status_code in (408, 429) or antwoord.status_code >= 500:
                antwoord.raise_for_status()  # tijdelijk probleem: stoppen en later opnieuw
            else:
                logger.error("Server wees pakmoment %s af (%s): %s", rij["id"], antwoord.status_code, antwoord.text[:200])

    def _stuur_status(self) -> None:
        status = db.get_bak_status()
        sleutel = (status["huidig_gewicht"], status["sensor_status"], status["laatste_melding"])
        nu = time.monotonic()
        if sleutel == self._laatste_status and nu - self._laatste_status_tijd < config.STATUS_HEARTBEAT:
            return
        antwoord = self._post("/api/ingest/status", json={
            "huidig_gewicht": status["huidig_gewicht"],
            "sensor_status": status["sensor_status"],
            "laatste_melding": status["laatste_melding"],
        })
        if antwoord.ok:
            self._laatste_status = sleutel
            self._laatste_status_tijd = nu
        elif antwoord.status_code >= 500:
            antwoord.raise_for_status()
        else:
            logger.error("Server wees status af (%s): %s", antwoord.status_code, antwoord.text[:200])

    def _post(self, pad: str, **kwargs) -> requests.Response:
        return self._sessie.post(config.SERVER_URL + pad, timeout=config.SYNC_TIMEOUT, **kwargs)
