"""
Testscript loadcell + HX711 (Project Smart World, sprint 1, US1)

Wat doet dit script?
1. Leest de HX711 uit via GPIO.
2. Tarreert (nulpunt bepalen) met een lege bak.
3. Kalibreert met een bekend gewicht (of laadt een eerder opgeslagen kalibratie).
4. Meet continu in gram en geeft een melding bij een afname van 5 gram of meer.
   Bijvullen (gewicht omhoog) geeft geen melding.

Aansluiting (BCM-nummers):
    HX711 VCC -> 3.3V (pin 1)
    HX711 GND -> GND  (pin 6)
    HX711 DT  -> GPIO 5 (pin 29)
    HX711 SCK -> GPIO 6 (pin 31)

Starten:
    python3 test_loadcell.py              # gebruikt opgeslagen kalibratie als die er is
    python3 test_loadcell.py --kalibreer  # forceer opnieuw kalibreren
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import RPi.GPIO as GPIO

# ---------- Instellingen ----------
DT_PIN = 5
SCK_PIN = 6
KALIBRATIE_BESTAND = Path(__file__).with_name("kalibratie.json")

AANTAL_METINGEN = 10      # aantal ruwe metingen dat we middelen voor een stabiele waarde
PAKMOMENT_DREMPEL = 5.0   # gram, uit het PvE (US1)
STABIEL_AANTAL = 3        # aantal metingen achter elkaar die ongeveer gelijk moeten zijn
STABIEL_MARGE = 1.0       # gram, zo weinig mag het gewicht verschillen om als stabiel te tellen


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
        """Eén ruwe meting (24 bit, kanaal A, gain 128). Geeft None bij een time-out."""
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

        # 25e puls: kiest kanaal A met gain 128 voor de volgende meting
        GPIO.output(self.sck, True)
        GPIO.output(self.sck, False)

        # Alle bits hoog (0xFFFFFF) of alle bits laag (0) is een leesfout: de HX711 ging
        # tijdens het uitlezen in slaapstand omdat SCK te lang hoog stond. Weggooien dus.
        if waarde == 0xFFFFFF or waarde == 0x000000:
            return None

        # 24 bit two's complement omzetten naar een gewoon getal
        if waarde & 0x800000:
            waarde -= 0x1000000
        return waarde

    def lees_gemiddeld(self, aantal=AANTAL_METINGEN):
        """Middelt meerdere metingen met de mediaan, zodat uitschieters wegvallen."""
        metingen = []
        pogingen = 0
        while len(metingen) < aantal and pogingen < aantal * 3:
            pogingen += 1
            m = self.lees_ruw()
            if m is not None:
                metingen.append(m)
        if not metingen:
            raise RuntimeError("Geen meting van de HX711 ontvangen. Check de bedrading (DT/SCK/VCC/GND).")

        # Uitschieters eruit halen: alles wat ver van de mediaan af zit gooien we weg.
        med = statistics.median(metingen)
        afwijkingen = [abs(m - med) for m in metingen]
        mad = statistics.median(afwijkingen)
        grens = max(mad * 5, 2000)  # minimaal 2000 counts ruimte, anders is de grens te streng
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


def meet_loop(hx):
    print("\nMeten gestart, stop met Ctrl+C.")
    print(f"Een afname van {PAKMOMENT_DREMPEL:.0f} gram of meer geeft een melding.\n")

    laatste_stabiel = hx.gewicht()
    recent = []

    while True:
        huidig = hx.gewicht()
        recent.append(huidig)
        recent = recent[-STABIEL_AANTAL:]

        print(f"Gewicht: {huidig:8.1f} g", end="\r")

        # Pas als het gewicht even stabiel is vergelijken we met het vorige stabiele gewicht,
        # anders zien we ook het schudden van de bak als pakmoment.
        if len(recent) == STABIEL_AANTAL and max(recent) - min(recent) <= STABIEL_MARGE:
            nieuw = statistics.mean(recent)
            verschil = nieuw - laatste_stabiel

            if verschil <= -PAKMOMENT_DREMPEL:
                print(f"\n>>> PAKMOMENT! {abs(verschil):.1f} g gepakt "
                      f"({time.strftime('%d-%m-%Y %H:%M:%S')})")
            elif verschil >= PAKMOMENT_DREMPEL:
                print(f"\n    Bijgevuld: +{verschil:.1f} g (geen melding)")

            if abs(verschil) >= PAKMOMENT_DREMPEL or abs(verschil) <= STABIEL_MARGE:
                laatste_stabiel = nieuw

        time.sleep(0.1)


def diagnose(hx):
    """Meet 10 seconden ruwe waarden zonder kalibratie, om te zien hoe stabiel de sensor is."""
    print("\nDiagnose: laat de loadcell 10 seconden met rust (niet aanraken, niet tegen de tafel stoten).")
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

    # Hoeveel metingen wijken sterk af van de mediaan? Dat wijst op storing / timingfouten.
    med = statistics.median(waarden)
    sd = statistics.pstdev(waarden) or 1
    uitschieters = sum(1 for w in waarden if abs(w - med) > 3 * sd)
    print(f"Uitschieters    : {uitschieters}")
    print("\nTip: deel de spreiding door je kalibratiefactor om te zien hoeveel gram het schommelt.")


def main():
    parser = argparse.ArgumentParser(description="Testscript loadcell met HX711")
    parser.add_argument("--kalibreer", action="store_true", help="opnieuw kalibreren")
    parser.add_argument("--diagnose", action="store_true", help="meet 10 sec ruwe waarden en toon spreiding")
    args = parser.parse_args()

    hx = HX711(DT_PIN, SCK_PIN)

    try:
        if args.diagnose:
            diagnose(hx)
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

        meet_loop(hx)

    except KeyboardInterrupt:
        print("\nGestopt.")
    finally:
        GPIO.cleanup()


if __name__ == "__main__":
    main()
