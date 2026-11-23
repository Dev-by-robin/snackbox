"""Testscript voor de hardware: loadcell, camera en buzzer los of samen (zonder dashboard).

Gebruik (op de Pi, vanuit de projectmap):
    python3 scripts/test_hardware.py --kalibreer       # loadcell tarreren en kalibreren
    python3 scripts/test_hardware.py --test loadcell   # 10 sec ruwe metingen (diagnose)
    python3 scripts/test_hardware.py --test camera --aantal 10
    python3 scripts/test_hardware.py --test buzzer
    python3 scripts/test_hardware.py                   # alles samen, polling + events
    python3 scripts/test_hardware.py --geen-camera     # of --geen-buzzer
"""

import argparse
import queue
import statistics
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from sensors.detector import PakmomentDetector  # noqa: E402

BUZZER_TEST_SECONDS = 5.0


def doe_kalibratie(hx):
    from sensors.loadcell import sla_kalibratie_op

    input("\nZorg dat de bak LEEG op de loadcell staat en druk op Enter om te tarreren...")
    hx.tarreer()
    print("Tarreren klaar.")

    while True:
        try:
            gram = float(input("Zet nu een bekend gewicht op de loadcell en vul het gewicht in gram in: "))
            if gram > 0:
                break
        except ValueError:
            pass
        print("Vul een getal groter dan 0 in.")

    input("Druk op Enter als het gewicht stil staat...")
    hx.kalibreer(gram)
    print(f"Kalibratiefactor: {hx.factor:.2f} (ruwe waarde per gram)")

    controle = hx.gewicht()
    print(f"Controle: gemeten {controle:.1f} g voor een gewicht van {gram:.1f} g "
          f"(afwijking {controle - gram:+.1f} g, doel is maximaal 5 g)")
    sla_kalibratie_op(hx)
    print(f"Kalibratie opgeslagen in {config.CALIBRATION_PATH}")


def test_loadcell(hx):
    """10 seconden ruwe waarden meten om te zien hoe stabiel de sensor is."""
    print("\nDiagnose: laat de loadcell 10 seconden met rust.")
    waarden = []
    start = time.time()
    while time.time() - start < 10:
        m = hx.lees_ruw()
        if m is not None:
            waarden.append(m)
    if len(waarden) < 5:
        print("Bijna geen metingen ontvangen, check de bedrading.")
        return

    spreiding = max(waarden) - min(waarden)
    med = statistics.median(waarden)
    sd = statistics.pstdev(waarden) or 1
    print(f"Aantal metingen : {len(waarden)}")
    print(f"Min / max       : {min(waarden)} / {max(waarden)}")
    print(f"Spreiding       : {spreiding}")
    print(f"Standaarddev.   : {statistics.pstdev(waarden):.0f}")
    print(f"Uitschieters    : {sum(1 for w in waarden if abs(w - med) > 3 * sd)}")
    if hx.factor != 1.0:
        print(f"Spreiding in gram: {spreiding / hx.factor:.2f} g")


def test_camera(aantal):
    from sensors.camera import Camera

    cam = Camera(config.PHOTOS_DIR, config.PHOTO_SIZE)
    print(f"Camera opgestart in {cam.opstarttijd:.2f} s (telt niet mee, camera blijft aan)\n")

    tijden = []
    for i in range(1, aantal + 1):
        naam, duur = cam.maak_foto()
        tijden.append(duur)
        pad = config.PHOTOS_DIR / naam
        ok = duur < config.MAX_PHOTO_SECONDS and pad.exists() and pad.stat().st_size > 0
        print(f"[{'OK ' if ok else 'FOUT'}] foto {i}: {duur:.3f} s -> {naam} ({pad.stat().st_size // 1024} KB)")
        time.sleep(0.5)
    cam.sluit()

    print("\n--- Resultaat ---")
    print(f"Gemiddeld:  {sum(tijden) / len(tijden):.3f} s")
    print(f"Langzaamst: {max(tijden):.3f} s")
    geslaagd = all(t < config.MAX_PHOTO_SECONDS for t in tijden)
    print(f"Criterium < {config.MAX_PHOTO_SECONDS} s: {'GEHAALD' if geslaagd else 'NIET GEHAALD'}")
    print(f"Foto's staan in: {config.PHOTOS_DIR}")


def test_buzzer():
    from sensors.buzzer import Buzzer

    buzzer = Buzzer()
    print(f"Buzzer test: {config.BUZZER_FREQ_LOW} Hz en {config.BUZZER_FREQ_HIGH} Hz afwisselend.")
    print("Staat de buzzer op 1 meter afstand nog duidelijk hoorbaar? (US4)")
    try:
        buzzer.speel(BUZZER_TEST_SECONDS)
    finally:
        buzzer.sluit()


def actie_worker(events, camera, buzzer):
    """Eigen thread, wacht op events uit de queue (event-driven)."""
    while True:
        event = events.get()
        if event is None:
            break
        if event[0] == "pakmoment":
            if buzzer is not None:
                buzzer.speel_async()
            if camera is not None:
                naam, duur = camera.maak_foto()
                print(f"    Foto: {naam} in {duur:.2f} s")


def live(hx, camera, buzzer):
    """Loadcell pollen, bij een pakmoment een event in de queue zetten."""
    events = queue.Queue()
    worker = threading.Thread(target=actie_worker, args=(events, camera, buzzer), daemon=True)
    worker.start()

    print("\nMeten gestart, stop met Ctrl+C.")
    detector = PakmomentDetector(hx.gewicht(config.MEASURE_READINGS))
    try:
        while True:
            gewicht = hx.gewicht(config.MEASURE_READINGS)
            print(f"Gewicht: {gewicht:8.1f} g", end="\r")
            uitkomst = detector.verwerk(gewicht)
            if uitkomst is not None:
                soort, gram = uitkomst
                if soort == "pakmoment":
                    print(f"\n>>> PAKMOMENT! {gram:.1f} g gepakt ({time.strftime('%H:%M:%S')})")
                elif soort == "bijgevuld":
                    print(f"\n    Bijgevuld: +{gram:.1f} g (geen melding)")
                else:
                    print("\n    Hand in de bak zonder afname (genegeerd)")
                events.put((soort, gram))
            time.sleep(config.POLL_INTERVAL)
    finally:
        events.put(None)
        worker.join(timeout=5)


def main():
    parser = argparse.ArgumentParser(description="Snackbox hardware testscript")
    parser.add_argument("--kalibreer", action="store_true", help="loadcell tarreren en kalibreren")
    parser.add_argument("--test", choices=["loadcell", "camera", "buzzer"], help="alleen 1 onderdeel testen")
    parser.add_argument("--aantal", type=int, default=5, help="aantal foto's bij --test camera")
    parser.add_argument("--geen-camera", action="store_true")
    parser.add_argument("--geen-buzzer", action="store_true")
    args = parser.parse_args()

    if args.test == "camera":
        test_camera(args.aantal)
        return
    if args.test == "buzzer":
        test_buzzer()
        return

    import RPi.GPIO as GPIO
    from sensors.loadcell import HX711, laad_kalibratie

    camera = buzzer = None
    hx = HX711()
    try:
        if args.kalibreer:
            doe_kalibratie(hx)
            return
        if not laad_kalibratie(hx):
            print("Nog geen kalibratie. Draai eerst: python3 scripts/test_hardware.py --kalibreer")
            return
        if args.test == "loadcell":
            test_loadcell(hx)
            return

        if hx.lees_ruw(timeout=2.0) is None:
            print("Geen reactie van de HX711. Controleer de bedrading en de pinnummers.")
            return
        if not args.geen_camera:
            from sensors.camera import Camera
            camera = Camera(config.PHOTOS_DIR, config.PHOTO_SIZE)
        if not args.geen_buzzer:
            from sensors.buzzer import Buzzer
            buzzer = Buzzer()
        live(hx, camera, buzzer)
    except KeyboardInterrupt:
        print("\nGestopt.")
    finally:
        if buzzer is not None:
            buzzer.sluit()
        if camera is not None:
            camera.sluit()
        GPIO.cleanup()


if __name__ == "__main__":
    main()
