"""Pi <-> server (modus 'sensor'): instellingen ophalen, pakmomenten en bakstatus doorsturen.

- Instellingen: de server is de enige plek waar je ze wijzigt. De Pi haalt ze elke ronde op en past
  verschillen meteen toe (en bewaart ze lokaal, zodat ze een herstart en een offline server overleven).
- Pakmomenten staan eerst in de lokale database van de Pi en worden daarna verstuurd. Is de server of het
  wifi weg, dan blijft alles lokaal staan en wordt het later alsnog verstuurd, in de juiste volgorde.
- Elk verzoek stuurt de gedeelde sleutel mee (header Authorization: Bearer ...).
"""

from __future__ import annotations

import logging
import threading
import time

import requests

import auth
import config
import db
import settings

logger = logging.getLogger(__name__)

MAX_WACHT = 60.0  # seconden, bovengrens van de wachttijd na mislukte pogingen


class SleutelFout(Exception):
    """De server accepteert onze sleutel niet: verschilt die op de Pi en de server?"""


class Synchronizer(threading.Thread):
    def __init__(self) -> None:
        super().__init__(daemon=True, name="snackbox-sync")
        self._stop_event = threading.Event()
        self._sessie = requests.Session()
        self._sessie.headers["Authorization"] = f"Bearer {auth.gedeelde_sleutel()}"
        self._laatste_status: tuple | None = None
        self._laatste_status_tijd = 0.0

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        wacht = config.SYNC_INTERVAL
        while not self._stop_event.is_set():
            try:
                self._haal_instellingen()
                self._stuur_pakmomenten()
                self._stuur_status()
                wacht = config.SYNC_INTERVAL
            except SleutelFout:
                wacht = MAX_WACHT
                logger.error("De server weigert de sleutel. Zet op de Pi dezelfde sleutel als op de server "
                             "(python3 scripts/shared_key.py --zet ...). Opnieuw over %.0f s", wacht)
            except requests.RequestException as exc:
                wacht = min(wacht * 2, MAX_WACHT)
                logger.warning("Server niet bereikbaar (%s), opnieuw over %.0f s", exc, wacht)
            except Exception:
                logger.exception("Onverwachte fout in sync")
                wacht = min(wacht * 2, MAX_WACHT)
            self._stop_event.wait(wacht)

    def _haal_instellingen(self) -> None:
        antwoord = self._verzoek("GET", "/api/ingest/settings")
        if not antwoord.ok:
            logger.error("Instellingen ophalen mislukt (%s): %s", antwoord.status_code, antwoord.text[:200])
            return
        nieuw = antwoord.json().get("settings") or {}
        huidig = settings.huidig()
        verschil = {k: v for k, v in nieuw.items() if k in huidig and huidig[k] != v}
        if not verschil:
            return
        try:
            settings.sla_op(verschil)
        except ValueError as exc:
            logger.error("Instellingen van de server niet toegepast: %s", exc)
            return
        logger.info("Instellingen van de server toegepast: %s", ", ".join(f"{k}={v}" for k, v in sorted(verschil.items())))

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
                    antwoord = self._verzoek("POST", "/api/ingest/pakmoment", data=data,
                                             files={"foto": (rij["foto_bestandsnaam"], f, "image/jpeg")})
            else:
                logger.warning("Foto %s ontbreekt, pakmoment wordt zonder foto verstuurd", pad)
                antwoord = self._verzoek("POST", "/api/ingest/pakmoment", data=data)

            if antwoord.ok:
                db.mark_synced(rij["id"])
            else:
                logger.error("Server wees pakmoment %s af (%s): %s", rij["id"], antwoord.status_code, antwoord.text[:200])

    def _stuur_status(self) -> None:
        status = db.get_bak_status()
        kenmerk = (status["huidig_gewicht"], status["sensor_status"], status["laatste_melding"])
        nu = time.monotonic()
        if kenmerk == self._laatste_status and nu - self._laatste_status_tijd < config.STATUS_HEARTBEAT:
            return
        antwoord = self._verzoek("POST", "/api/ingest/status", json={
            "huidig_gewicht": status["huidig_gewicht"],
            "sensor_status": status["sensor_status"],
            "laatste_melding": status["laatste_melding"],
        })
        if antwoord.ok:
            self._laatste_status = kenmerk
            self._laatste_status_tijd = nu
        else:
            logger.error("Server wees status af (%s): %s", antwoord.status_code, antwoord.text[:200])

    def _verzoek(self, methode: str, pad: str, **kwargs) -> requests.Response:
        """Doe een verzoek. Sleutelfout of tijdelijk serverprobleem: stoppen en de hele ronde later opnieuw."""
        antwoord = self._sessie.request(methode, config.SERVER_URL + pad, timeout=config.SYNC_TIMEOUT, **kwargs)
        if antwoord.status_code in (401, 403):
            raise SleutelFout()
        if antwoord.status_code in (408, 429) or antwoord.status_code >= 500:
            antwoord.raise_for_status()
        return antwoord
