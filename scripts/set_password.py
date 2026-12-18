"""Stel het beheerderswachtwoord in (of wijzig het) voor de instellingenpagina.

Gebruik op de machine waar het dashboard draait, met dezelfde SNACKBOX_*-variabelen als de service:
    python scripts/set_password.py

Het wachtwoord wordt alleen als hash opgeslagen in data/admin_password. Bestaande sessies blijven
geldig tot ze verlopen; verwijder data/secret_key en herstart de service om iedereen direct uit te loggen.
"""

import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import auth    # noqa: E402
import config  # noqa: E402


def main() -> None:
    print(f"Wachtwoordbestand: {config.ADMIN_PASSWORD_FILE}")
    if auth.wachtwoord_ingesteld():
        print("Er is al een wachtwoord ingesteld; dit vervangt het.")
    eerste = getpass.getpass("Nieuw wachtwoord: ")
    tweede = getpass.getpass("Nog een keer: ")
    if eerste != tweede:
        sys.exit("De wachtwoorden zijn niet gelijk. Er is niets gewijzigd.")
    try:
        auth.zet_wachtwoord(eerste)
    except ValueError as exc:
        sys.exit(f"{exc} Er is niets gewijzigd.")
    print("Wachtwoord opgeslagen. Herstart is niet nodig.")


if __name__ == "__main__":
    main()
