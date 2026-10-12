"""
Testscript camera (US3: Foto maken)
Checkt de acceptatiecriteria van sprint 1:
  - er kan met Python een foto gemaakt worden
  - de foto wordt opgeslagen met datum en tijd in de bestandsnaam
  - een foto maken duurt minder dan 2 seconden

Gebruik:  python3 test_camera.py          (5 testfoto's)
          python3 test_camera.py 10       (10 testfoto's)
"""

import sys
import time
from datetime import datetime
from pathlib import Path

from picamera2 import Picamera2

FOTO_MAP = Path.home() / "snackbox" / "fotos"
MAX_TIJD = 2.0  # seconden, uit de acceptatiecriteria
AANTAL = int(sys.argv[1]) if len(sys.argv) > 1 else 5


def maak_foto(cam):
    # Bestandsnaam met datum en tijd, ms erbij zodat snel achter elkaar geen duplicaten geeft
    naam = datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")[:-3] + ".jpg"
    pad = FOTO_MAP / naam
    cam.capture_file(str(pad))
    return pad


def main():
    FOTO_MAP.mkdir(parents=True, exist_ok=True)

    # 1. Opstarten camera (koude start, gebeurt in het echte script maar 1 keer)
    t0 = time.perf_counter()
    cam = Picamera2()
    cam.configure(cam.create_still_configuration(main={"size": (1920, 1080)}))
    cam.start()
    time.sleep(1)  # even laten inregelen (belichting/witbalans)
    opstart = time.perf_counter() - t0
    print(f"Camera opgestart in {opstart:.2f} s (telt niet mee, camera blijft aan)\n")

    # 2. Foto's maken en tijd meten
    tijden = []
    for i in range(1, AANTAL + 1):
        start = time.perf_counter()
        pad = maak_foto(cam)
        duur = time.perf_counter() - start
        tijden.append(duur)

        ok_tijd = duur < MAX_TIJD
        ok_bestand = pad.exists() and pad.stat().st_size > 0
        status = "OK " if ok_tijd and ok_bestand else "FOUT"
        print(f"[{status}] foto {i}: {duur:.3f} s -> {pad.name} ({pad.stat().st_size // 1024} KB)")
        time.sleep(0.5)

    cam.stop()
    cam.close()

    # 3. Samenvatting
    print("\n--- Resultaat ---")
    print(f"Gemiddeld: {sum(tijden) / len(tijden):.3f} s")
    print(f"Snelst:    {min(tijden):.3f} s")
    print(f"Langzaamst: {max(tijden):.3f} s")
    geslaagd = all(t < MAX_TIJD for t in tijden)
    print(f"Criterium < {MAX_TIJD} s: {'GEHAALD' if geslaagd else 'NIET GEHAALD'}")
    print(f"Foto's staan in: {FOTO_MAP}")


if __name__ == "__main__":
    main()
