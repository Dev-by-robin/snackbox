"""Raspberry Pi Camera via Picamera2 (US3)."""

from __future__ import annotations

import threading
import time
from datetime import datetime
from pathlib import Path


class Camera:
    def __init__(self, foto_map: Path, formaat: tuple[int, int] | None) -> None:
        from picamera2 import Picamera2  # type: ignore

        foto_map.mkdir(parents=True, exist_ok=True)
        self.foto_map = foto_map
        self._lock = threading.Lock()  # 1 foto tegelijk

        # camera start maar 1 keer op en blijft aan, anders duurt een foto te lang
        t0 = time.perf_counter()
        self.cam = Picamera2()
        if formaat:
            cam_config = self.cam.create_still_configuration(main={"size": formaat})
        else:
            cam_config = self.cam.create_still_configuration()
        self.cam.configure(cam_config)
        self.cam.start()
        time.sleep(1)  # belichting laten inregelen
        self.opstarttijd = time.perf_counter() - t0

    def maak_foto(self, ts: datetime | None = None):
        """Maakt een foto, geeft (bestandsnaam, duur) terug."""
        ts = ts or datetime.now()
        start = time.perf_counter()
        # ms in de naam, anders dubbele namen bij snelle foto's
        naam = f"pak_{ts.strftime('%Y%m%d_%H%M%S')}_{ts.microsecond // 1000:03d}.jpg"
        with self._lock:
            self.cam.capture_file(str(self.foto_map / naam))
        return naam, time.perf_counter() - start

    def sluit(self) -> None:
        self.cam.stop()
        self.cam.close()
