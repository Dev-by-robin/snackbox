"""Gedeelde sleutel tussen de Pi en de dashboard-server: maken, tonen of instellen.

Op de server (maakt er een als die er nog niet is en toont hem):
    python3 scripts/shared_key.py

Op de Pi (dezelfde sleutel instellen):
    python3 scripts/shared_key.py --zet <sleutel van de server>

De sleutel staat in data/shared_key (alleen leesbaar voor de eigenaar). Herstart daarna de service.
Nieuwe sleutel nodig, bijvoorbeeld als hij is uitgelekt? Gebruik --nieuw op de server en zet hem opnieuw op de Pi.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import auth    # noqa: E402
import config  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    groep = p.add_mutually_exclusive_group()
    groep.add_argument("--zet", metavar="SLEUTEL", help="stel deze sleutel in (op de Pi)")
    groep.add_argument("--nieuw", action="store_true", help="maak een nieuwe sleutel, ook als er al een is")
    args = p.parse_args()

    if args.zet:
        try:
            auth.zet_gedeelde_sleutel(args.zet)
        except ValueError as exc:
            sys.exit(f"{exc} Er is niets gewijzigd.")
        print(f"Sleutel opgeslagen in {config.SHARED_KEY_FILE}. Herstart de service.")
        return

    sleutel = auth.gedeelde_sleutel()
    if args.nieuw or not sleutel:
        sleutel = auth.maak_gedeelde_sleutel()
        print(f"Nieuwe sleutel gemaakt in {config.SHARED_KEY_FILE}. Herstart de service.")
    print("Zet deze sleutel op de Pi met:")
    print(f"    python3 scripts/shared_key.py --zet {sleutel}")


if __name__ == "__main__":
    main()
