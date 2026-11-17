"""Los testscript om opgeslagen pakmomenten direct uit SQLite uit te lezen (US2)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
import db      # noqa: E402


def main() -> None:
    print(f"Database pad: {config.DB_PATH}")
    if not config.DB_PATH.exists():
        print("Database bestaat nog niet. Start eerst app.py.")
        return

    status = db.get_bak_status()
    events = db.get_pakmomenten(limit=25)
    print(f"Huidig bakgewicht: {status['huidig_gewicht']} g ({status['sensor_status']})")
    print(f"Aantal pakmomenten (max 25 getoond): {len(events)}")
    print("-" * 72)
    for ev in events:
        print(
            f"#{ev['id']:>3} | {ev['datum']} {ev['tijd']} | -{ev['gram']:>5.1f} g | "
            f"{ev['persoon']:<10} | {ev['foto_bestandsnaam']}"
        )


if __name__ == "__main__":
    main()
