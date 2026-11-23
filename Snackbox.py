"""
Snackbox testscript: loadcell, camera en buzzer in 1 script.

De loadcell wordt gepolld. Bij een pakmoment gaat er een event in een queue,
een aparte thread pakt dat op en doet de foto en de buzzer.

Pinnen (BCM):
    HX711: VCC 3.3V (pin 1), GND (pin 9), DT GPIO 5 (pin 29), SCK GPIO 6 (pin 31)
    Buzzer: + GPIO 18 (pin 12), - GND (pin 14)
    Camera: CSI-poort

Gebruik:
    python3 snackbox_test.py
    python3 snackbox_test.py --kalibreer
    python3 snackbox_test.py --test loadcell
    python3 snackbox_test.py --test camera --aantal 10
    python3 snackbox_test.py --test buzzer
    python3 snackbox_test.py --geen-camera
    python3 snackbox_test.py --geen-buzzer
"""

import argparse
import json
import queue
import statistics
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import RPi.GPIO as GPIO

# Instellingen
# pinnen (BCM)
DT_PIN = 5
SCK_PIN = 6
BUZZER_PIN = 18

# Loadcell
KALIBRATIE_BESTAND = Path(__file__).with_name("kalibratie.json")
AANTAL_METINGEN = 10      # ruwe metingen per waarde (tarreren, kalibreren)
METINGEN_LOOP = 3         # ruwe metingen per waarde in de meetlus
PAKMOMENT_DREMPEL = 5.0   # gram, uit het PvE (US1)
STABIEL_AANTAL = 3        # aantal waarden achter elkaar dat gelijk moet zijn
STABIEL_MARGE = 1.0       # gram, maximaal verschil om als stabiel te tellen
POLL_INTERVAL = 0.1       # seconden tussen 2 metingen

# Camera
FOTO_MAP = Path.home() / "snackbox" / "fotos"
FOTO_FORMAAT = (1640, 1232)  # volledig beeld voor Camera Module v2, zie opmerking hieronder
# Een 1920x1080 foto gebruikt een uitgesneden sensormodus, daardoor is het beeld ingezoomd.
# Ander cameramodel: v1 (1296, 972), v3 (2304, 1296), HQ (2028, 1520), of None voor volle resolutie.
MAX_FOTO_TIJD = 2.0       # seconden (US3)

# Buzzer
FREQ_LAAG = 2000          # Hz
FREQ_HOOG = 3000          # Hz
WISSEL_TIJD = 0.5         # seconden per toon
BUZZER_DUUR = 3.0         # seconden geluid bij een pakmoment
BUZZER_TEST_DUUR = 5.0    # seconden geluid bij --test buzzer


# Loadcell + HX711

class HX711:
    def __init__(self, dt_pin, sck_pin):
        self.dt = dt_pin
        self.sck = sck_pin
        self.offset = 0
        self.factor = 1.0  # ruwe waarde per gram

        GPIO.setmode(GPIO.BCM)
        GPIO.setup(self.sck, GPIO.OUT)
        GPIO.setup(self.dt, GPIO.IN)
        GPIO.output(self.sck, False)

    def klaar(self):
        # DT gaat laag als er een nieuwe meting klaarstaat
        return GPIO.input(self.dt) == 0

    def lees_ruw(self, timeout=1.0):
        """1 ruwe meting. Geeft None bij een time-out of leesfout."""
        start = time.time()
        while not self.klaar():
            if time.time() - start > timeout:
                return None
            time.sleep(0.001)

        waarde = 0
        for _ in range(24):
            GPIO.output(self.sck, True)
            GPIO.output(self.sck, False)
            waarde = (waarde << 1) | GPIO.input(self.dt)

        # 25e puls: kanaal A, gain 128
        GPIO.output(self.sck, True)
        GPIO.output(self.sck, False)

        # 0xFFFFFF en 0 zijn leesfouten (SCK stond te lang hoog), die gooien we weg
        if waarde == 0xFFFFFF or waarde == 0x000000:
            return None

        # 24 bit two's complement
        if waarde & 0x800000:
            waarde -= 0x1000000
        return waarde

    def lees_gemiddeld(self, aantal=AANTAL_METINGEN):
        """Mediaan van meerdere metingen, uitschieters vallen weg."""
        metingen = []
        pogingen = 0
        while len(metingen) < aantal and pogingen < aantal * 3:
            pogingen += 1
            m = self.lees_ruw()
            if m is not None:
                metingen.append(m)
        if not metingen:
            raise RuntimeError("Geen meting van de HX711 ontvangen. Check de bedrading (DT/SCK/VCC/GND).")

        # uitschieters filteren
        med = statistics.median(metingen)
        afwijkingen = [abs(m - med) for m in metingen]
        mad = statistics.median(afwijkingen)
        grens = max(mad * 5, 2000)
        schoon = [m for m in metingen if abs(m - med) <= grens]
        return statistics.median(schoon) if schoon else med

    def tarreer(self):
        self.offset = self.lees_gemiddeld(AANTAL_METINGEN * 2)

    def kalibreer(self, bekend_gewicht_gram):
        ruw = self.lees_gemiddeld(AANTAL_METINGEN * 2)
        verschil = ruw - self.offset
        if verschil == 0:
            raise RuntimeError("Geen verschil gemeten. Staat het gewicht echt op de loadcell?")
        self.factor = verschil / bekend_gewicht_gram

    def gewicht(self, aantal=AANTAL_METINGEN):
        return (self.lees_gemiddeld(aantal) - self.offset) / self.factor


def sla_kalibratie_op(hx):
    with open(KALIBRATIE_BESTAND, "w") as f:
        json.dump({"offset": hx.offset, "factor": hx.factor}, f)
    print(f"Kalibratie opgeslagen in {KALIBRATIE_BESTAND.name}")


def laad_kalibratie(hx):
    if not KALIBRATIE_BESTAND.exists():
        return False
    with open(KALIBRATIE_BESTAND) as f:
        data = json.load(f)
    hx.offset = data["offset"]
    hx.factor = data["factor"]
    print(f"Kalibratie geladen uit {KALIBRATIE_BESTAND.name}")
    return True


def doe_kalibratie(hx):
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

    print(f"Aantal metingen : {len(waarden)}")
    print(f"Min / max       : {min(waarden)} / {max(waarden)}")
    print(f"Spreiding       : {max(waarden) - min(waarden)}")
    print(f"Standaarddev.   : {statistics.pstdev(waarden):.0f}")
    print(f"Mediaan         : {statistics.median(waarden):.0f}")

    med = statistics.median(waarden)
    sd = statistics.pstdev(waarden) or 1
    uitschieters = sum(1 for w in waarden if abs(w - med) > 3 * sd)
    print(f"Uitschieters    : {uitschieters}")
    if hx.factor != 1.0:
        print(f"Spreiding in gram: {(max(waarden) - min(waarden)) / hx.factor:.2f} g")
    else:
        print("Nog niet gekalibreerd, dus de spreiding is in counts.")


class PakmomentDetector:
    """Kijkt of er iets gepakt of bijgevuld is."""

    def __init__(self, start_gewicht):
        self.laatste_stabiel = start_gewicht
        self.recent = []

    def verwerk(self, huidig):
        """Geeft ('pakmoment', gram), ('bijgevuld', gram) of None terug."""
        self.recent.append(huidig)
        self.recent = self.recent[-STABIEL_AANTAL:]

        # alleen vergelijken als het gewicht stabiel is, anders telt schudden ook
        if len(self.recent) < STABIEL_AANTAL or max(self.recent) - min(self.recent) > STABIEL_MARGE:
            return None

        nieuw = statistics.mean(self.recent)
        verschil = nieuw - self.laatste_stabiel
        uitkomst = None

        if verschil <= -PAKMOMENT_DREMPEL:
            uitkomst = ("pakmoment", abs(verschil))
        elif verschil >= PAKMOMENT_DREMPEL:
            uitkomst = ("bijgevuld", verschil)

        if abs(verschil) >= PAKMOMENT_DREMPEL or abs(verschil) <= STABIEL_MARGE:
            self.laatste_stabiel = nieuw

        return uitkomst


# Camera

class Camera:
    def __init__(self):
        from picamera2 import Picamera2

        FOTO_MAP.mkdir(parents=True, exist_ok=True)

        # camera start maar 1 keer op en blijft aan, anders duurt een foto te lang
        t0 = time.perf_counter()
        self.cam = Picamera2()
        self.cam.configure(self.cam.create_still_configuration(main={"size": FOTO_FORMAAT} if FOTO_FORMAAT else {}))
        self.cam.start()
        time.sleep(1)  # belichting laten inregelen
        self.opstarttijd = time.perf_counter() - t0

    def maak_foto(self):
        """Maakt een foto, geeft (pad, duur) terug."""
        start = time.perf_counter()
        # ms in de naam, anders dubbele namen bij snelle foto's
        naam = datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")[:-3] + ".jpg"
        pad = FOTO_MAP / naam
        self.cam.capture_file(str(pad))
        return pad, time.perf_counter() - start

    def sluit(self):
        self.cam.stop()
        self.cam.close()


def test_camera(aantal):
    cam = Camera()
    print(f"Camera opgestart in {cam.opstarttijd:.2f} s (telt niet mee, camera blijft aan)\n")

    tijden = []
    for i in range(1, aantal + 1):
        pad, duur = cam.maak_foto()
        tijden.append(duur)

        ok_tijd = duur < MAX_FOTO_TIJD
        ok_bestand = pad.exists() and pad.stat().st_size > 0
        status = "OK " if ok_tijd and ok_bestand else "FOUT"
        print(f"[{status}] foto {i}: {duur:.3f} s -> {pad.name} ({pad.stat().st_size // 1024} KB)")
        time.sleep(0.5)

    cam.sluit()

    print("\n--- Resultaat ---")
    print(f"Gemiddeld:  {sum(tijden) / len(tijden):.3f} s")
    print(f"Snelst:     {min(tijden):.3f} s")
    print(f"Langzaamst: {max(tijden):.3f} s")
    geslaagd = all(t < MAX_FOTO_TIJD for t in tijden)
    print(f"Criterium < {MAX_FOTO_TIJD} s: {'GEHAALD' if geslaagd else 'NIET GEHAALD'}")
    print(f"Foto's staan in: {FOTO_MAP}")


# Buzzer

class Buzzer:
    def __init__(self, pin=BUZZER_PIN):
        from gpiozero import PWMOutputDevice

        self.pwm = PWMOutputDevice(pin, initial_value=0, frequency=FREQ_LAAG)
        self._thread = None

    def speel(self, duur=BUZZER_DUUR):
        """Wisselt tussen 2 tonen."""
        self.pwm.value = 0.5
        einde = time.time() + duur
        hoog = False
        try:
            while time.time() < einde:
                self.pwm.frequency = FREQ_HOOG if hoog else FREQ_LAAG
                hoog = not hoog
                time.sleep(WISSEL_TIJD)
        finally:
            self.pwm.value = 0

    def speel_async(self, duur=BUZZER_DUUR):
        """Geluid op de achtergrond, zodat het meten doorgaat."""
        if self._thread is not None and self._thread.is_alive():
            return  # klinkt al
        self._thread = threading.Thread(target=self.speel, args=(duur,), daemon=True)
        self._thread.start()

    def sluit(self):
        if self._thread is not None:
            self._thread.join(timeout=BUZZER_DUUR + 1)
        self.pwm.value = 0
        self.pwm.close()


def test_buzzer():
    buzzer = Buzzer()
    print(f"Buzzer test: {FREQ_LAAG} Hz en {FREQ_HOOG} Hz afwisselend, {BUZZER_TEST_DUUR:.0f} seconden.")
    print("Staat de buzzer op 1 meter afstand nog duidelijk hoorbaar? (acceptatiecriterium US4)")
    try:
        buzzer.speel(BUZZER_TEST_DUUR)
    finally:
        buzzer.sluit()


# Pakmoment afhandelen

def actie_worker(events, camera, buzzer):
    """Eigen thread, wacht op events uit de queue."""
    while True:
        event = events.get()
        if event is None:  # stopsignaal
            break

        soort, gram, tijd = event
        if soort == "pakmoment":
            if buzzer is not None:
                buzzer.speel_async()
            if camera is not None:
                try:
                    pad, duur = camera.maak_foto()
                    oordeel = "OK" if duur < MAX_FOTO_TIJD else f"TE LANGZAAM (max {MAX_FOTO_TIJD:.0f} s)"
                    print(f"    Foto: {pad.name} in {duur:.2f} s [{oordeel}]")
                except Exception as e:
                    print(f"    Foto maken mislukt: {e}")


def meet_loop(hx, events):
    print("\nMeten gestart, stop met Ctrl+C.")
    print(f"Een afname van {PAKMOMENT_DREMPEL:.0f} gram of meer geeft een pakmoment.\n")

    detector = PakmomentDetector(hx.gewicht(METINGEN_LOOP))

    while True:
        huidig = hx.gewicht(METINGEN_LOOP)
        print(f"Gewicht: {huidig:8.1f} g", end="\r")

        uitkomst = detector.verwerk(huidig)
        if uitkomst is not None:
            soort, gram = uitkomst
            tijd = time.strftime("%d-%m-%Y %H:%M:%S")
            if soort == "pakmoment":
                print(f"\n>>> PAKMOMENT! {gram:.1f} g gepakt ({tijd})")
            else:
                print(f"\n    Bijgevuld: +{gram:.1f} g (geen melding)")
            events.put((soort, gram, tijd))

        time.sleep(POLL_INTERVAL)


# Main

def main():
    parser = argparse.ArgumentParser(description="Snackbox testscript: loadcell, camera en buzzer samen")
    parser.add_argument("--kalibreer", action="store_true", help="opnieuw kalibreren")
    parser.add_argument("--test", choices=["loadcell", "camera", "buzzer"],
                        help="alleen 1 onderdeel testen")
    parser.add_argument("--aantal", type=int, default=5, help="aantal foto's bij --test camera (standaard 5)")
    parser.add_argument("--geen-camera", action="store_true", help="camera niet gebruiken")
    parser.add_argument("--geen-buzzer", action="store_true", help="buzzer niet gebruiken")
    args = parser.parse_args()

    hx = camera = buzzer = worker = None
    events = queue.Queue()

    try:
        if args.test == "camera":
            test_camera(args.aantal)
            return
        if args.test == "buzzer":
            test_buzzer()
            return

        hx = HX711(DT_PIN, SCK_PIN)

        if args.test == "loadcell":
            laad_kalibratie(hx)
            test_loadcell(hx)
            return

        print("HX711 testen...")
        test = hx.lees_ruw(timeout=2.0)
        if test is None:
            print("Geen reactie van de HX711. Controleer de bedrading en de pinnummers.")
            sys.exit(1)
        print(f"Eerste ruwe meting: {test}")

        if args.kalibreer or not laad_kalibratie(hx):
            doe_kalibratie(hx)
        else:
            input("\nZet de lege bak op de loadcell en druk op Enter om opnieuw te tarreren...")
            hx.tarreer()

        if not args.geen_camera:
            print("Camera opstarten...")
            camera = Camera()
            print(f"Camera klaar in {camera.opstarttijd:.2f} s")
        if not args.geen_buzzer:
            buzzer = Buzzer()

        worker = threading.Thread(target=actie_worker, args=(events, camera, buzzer), daemon=True)
        worker.start()

        meet_loop(hx, events)

    except KeyboardInterrupt:
        print("\nGestopt.")
    finally:
        if worker is not None:
            events.put(None)
            worker.join(timeout=5)
        if buzzer is not None:
            buzzer.sluit()
        if camera is not None:
            camera.sluit()
        if hx is not None:
            GPIO.cleanup()


if __name__ == "__main__":
    main()
