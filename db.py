"""SQLite-databaselaag voor de Snackbox (US2, US5, US6, US7)."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta
from typing import Any

import config


def get_connection() -> sqlite3.Connection:
    """Maak een veilige SQLite-connectie met Row-factory en WAL-modus."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(config.DB_PATH), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db() -> None:
    """Initialiseer de tabellen als ze nog niet bestaan."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pakmomenten (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                datum TEXT NOT NULL,
                tijd TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                gram REAL NOT NULL,
                foto_bestandsnaam TEXT NOT NULL,
                persoon TEXT NOT NULL DEFAULT 'Onbekend',
                is_demo INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bak_status (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                huidig_gewicht REAL NOT NULL DEFAULT 420.0,
                laatst_bijgewerkt TEXT NOT NULL,
                sensor_status TEXT NOT NULL DEFAULT 'gereed',
                laatste_melding TEXT NOT NULL DEFAULT 'Weegschaal gekalibreerd en actief'
            );
            """
        )
        _migreer(conn)
        now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        conn.execute(
            """
            INSERT OR IGNORE INTO bak_status (id, huidig_gewicht, laatst_bijgewerkt, sensor_status, laatste_melding)
            VALUES (1, 420.0, ?, 'gereed', 'Weegschaal gekalibreerd en actief');
            """,
            (now_iso,),
        )
        conn.commit()


def _migreer(conn: sqlite3.Connection) -> None:
    """Voeg de kolommen voor het doorsturen naar de server toe aan een bestaande database."""
    kolommen = {r["name"] for r in conn.execute("PRAGMA table_info(pakmomenten);")}
    if "bron_id" not in kolommen:
        conn.execute("ALTER TABLE pakmomenten ADD COLUMN bron_id TEXT;")
    if "gesynchroniseerd" not in kolommen:
        # bestaande regels tellen als al verstuurd, zodat oude testdata niet naar de server gaat
        conn.execute("ALTER TABLE pakmomenten ADD COLUMN gesynchroniseerd INTEGER NOT NULL DEFAULT 1;")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_pakmomenten_bron_id ON pakmomenten(bron_id);")


def log_pakmoment(
    gram: float,
    foto_bestandsnaam: str,
    timestamp: datetime | None = None,
    persoon: str = "Onbekend",
    is_demo: bool = False,
    bron_id: str | None = None,
) -> int:
    """Sla een nieuw pakmoment op en geef het nieuwe record-ID terug.

    bron_id is een uniek ID per pakmoment, zodat de server een opnieuw verstuurd pakmoment herkent.
    In modus 'sensor' wordt het pakmoment gemarkeerd als nog niet naar de server gestuurd.
    """
    bron_id = bron_id or uuid.uuid4().hex
    gesynchroniseerd = 0 if config.MODE == "sensor" else 1
    ts = timestamp or datetime.now()
    datum = ts.strftime("%Y-%m-%d")
    tijd = ts.strftime("%H:%M:%S")
    ts_iso = ts.strftime("%Y-%m-%dT%H:%M:%S")
    gram_clean = round(float(gram), 1)

    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO pakmomenten
                (datum, tijd, timestamp, gram, foto_bestandsnaam, persoon, is_demo, bron_id, gesynchroniseerd)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (datum, tijd, ts_iso, gram_clean, foto_bestandsnaam, persoon.strip() or "Onbekend", int(is_demo),
             bron_id, gesynchroniseerd),
        )
        conn.commit()
        return int(cursor.lastrowid)


def get_pakmoment_id_by_bron(bron_id: str) -> int | None:
    """Zoek een pakmoment op bron_id. None als het nog niet bestaat."""
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM pakmomenten WHERE bron_id = ?;", (bron_id,)).fetchone()
        return int(row["id"]) if row else None


def get_unsynced(limit: int = 20) -> list[dict[str, Any]]:
    """Pakmomenten die nog niet naar de server zijn gestuurd, oudste eerst (alleen modus 'sensor')."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM pakmomenten WHERE gesynchroniseerd = 0 ORDER BY id ASC LIMIT ?;", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def mark_synced(event_id: int) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE pakmomenten SET gesynchroniseerd = 1 WHERE id = ?;", (event_id,))
        conn.commit()


def update_bak_status(
    huidig_gewicht: float | None = None,
    sensor_status: str | None = None,
    laatste_melding: str | None = None,
) -> dict[str, Any]:
    """Werk de actuele weegschaalstatus bij."""
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    with get_connection() as conn:
        current = conn.execute("SELECT * FROM bak_status WHERE id = 1;").fetchone()
        new_weight = round(
            float(huidig_gewicht if huidig_gewicht is not None else current["huidig_gewicht"]),
            1,
        )
        new_status = sensor_status if sensor_status is not None else current["sensor_status"]
        new_msg = laatste_melding if laatste_melding is not None else current["laatste_melding"]

        conn.execute(
            """
            UPDATE bak_status
            SET huidig_gewicht = ?, laatst_bijgewerkt = ?, sensor_status = ?, laatste_melding = ?
            WHERE id = 1;
            """,
            (max(0.0, new_weight), now_iso, new_status, new_msg),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM bak_status WHERE id = 1;").fetchone()
        return dict(row)


def get_bak_status() -> dict[str, Any]:
    """Haal de huidige status van de snackbak op."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM bak_status WHERE id = 1;").fetchone()
        data = dict(row) if row else {
            "huidig_gewicht": 0.0,
            "laatst_bijgewerkt": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "sensor_status": "onbekend",
            "laatste_melding": "",
        }
    pct = min(100, max(0, round((data["huidig_gewicht"] / config.BOWL_CAPACITY_GRAMS) * 100)))
    data["vulpercentage"] = pct
    data["capaciteit_gram"] = config.BOWL_CAPACITY_GRAMS
    return data


def get_pakmomenten(limit: int = 100, persoon: str | None = None) -> list[dict[str, Any]]:
    """Haal pakmomenten op, nieuwste bovenaan (US6)."""
    with get_connection() as conn:
        if persoon and persoon != "alle":
            rows = conn.execute(
                """
                SELECT * FROM pakmomenten
                WHERE persoon = ?
                ORDER BY timestamp DESC, id DESC
                LIMIT ?;
                """,
                (persoon, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM pakmomenten
                ORDER BY timestamp DESC, id DESC
                LIMIT ?;
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def tag_persoon(event_id: int, persoon: str) -> bool:
    """Koppel handmatig een naam aan een pakmoment-foto (US7 fallback)."""
    clean_name = persoon.strip()[:40] or "Onbekend"
    with get_connection() as conn:
        cur = conn.execute(
            "UPDATE pakmomenten SET persoon = ? WHERE id = ?;",
            (clean_name, event_id),
        )
        conn.commit()
        return cur.rowcount > 0


def delete_all_pakmomenten() -> int:
    """Verwijder alle pakmomenten en de bijbehorende foto's. Geeft het aantal pakmomenten terug."""
    with get_connection() as conn:
        namen = [r["foto_bestandsnaam"] for r in conn.execute("SELECT foto_bestandsnaam FROM pakmomenten;")]
        cur = conn.execute("DELETE FROM pakmomenten;")
        conn.commit()
        aantal = cur.rowcount
    for naam in namen:
        try:
            (config.PHOTOS_DIR / naam).unlink()
        except OSError:
            pass
    return aantal


def count_events() -> int:
    """Tel totaal aantal opgeslagen pakmomenten."""
    with get_connection() as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM pakmomenten;").fetchone()
        return int(row["c"]) if row else 0


def get_dashboard_stats() -> dict[str, Any]:
    """Bereken dagtotalen, piekuren en top-snackers voor het dashboard (US5)."""
    today = datetime.now().date()
    today_str = today.strftime("%Y-%m-%d")

    dag_namen = ["Ma", "Di", "Wo", "Do", "Vr", "Za", "Zo"]
    last_7_dates = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    date_keys = [d.strftime("%Y-%m-%d") for d in last_7_dates]

    with get_connection() as conn:
        today_row = conn.execute(
            """
            SELECT COUNT(*) AS aantal, COALESCE(SUM(gram), 0) AS totaal_gram
            FROM pakmomenten
            WHERE datum = ?;
            """,
            (today_str,),
        ).fetchone()

        total_row = conn.execute(
            """
            SELECT COUNT(*) AS aantal,
                   COALESCE(SUM(gram), 0) AS totaal_gram,
                   COALESCE(AVG(gram), 0) AS gem_gram
            FROM pakmomenten;
            """
        ).fetchone()

        day_rows = conn.execute(
            """
            SELECT datum, COUNT(*) AS aantal, COALESCE(SUM(gram), 0) AS totaal_gram
            FROM pakmomenten
            WHERE datum >= ?
            GROUP BY datum;
            """,
            (date_keys[0],),
        ).fetchall()
        day_map = {r["datum"]: dict(r) for r in day_rows}

        hour_rows = conn.execute(
            """
            SELECT CAST(substr(tijd, 1, 2) AS INTEGER) AS uur,
                   COUNT(*) AS aantal,
                   COALESCE(SUM(gram), 0) AS totaal_gram
            FROM pakmomenten
            GROUP BY uur;
            """
        ).fetchall()
        hour_map = {int(r["uur"]): dict(r) for r in hour_rows}

        snacker_rows = conn.execute(
            """
            SELECT persoon, COUNT(*) AS aantal, COALESCE(SUM(gram), 0) AS totaal_gram
            FROM pakmomenten
            GROUP BY persoon
            ORDER BY totaal_gram DESC, aantal DESC
            LIMIT 6;
            """
        ).fetchall()

    per_dag = []
    for d in last_7_dates:
        key = d.strftime("%Y-%m-%d")
        entry = day_map.get(key, {"aantal": 0, "totaal_gram": 0.0})
        per_dag.append(
            {
                "datum": key,
                "dag_kort": dag_namen[d.weekday()],
                "datum_kort": d.strftime("%d/%m"),
                "aantal": int(entry["aantal"]),
                "totaal_gram": round(float(entry["totaal_gram"]), 1),
            }
        )

    piekuren = []
    for h in range(24):
        entry = hour_map.get(h, {"aantal": 0, "totaal_gram": 0.0})
        piekuren.append(
            {
                "uur": h,
                "label": f"{h:02d}",
                "aantal": int(entry["aantal"]),
                "totaal_gram": round(float(entry["totaal_gram"]), 1),
            }
        )

    top_hour = max(piekuren, key=lambda x: (x["aantal"], x["totaal_gram"]), default={"uur": 15, "aantal": 0})

    return {
        "vandaag": {
            "aantal": int(today_row["aantal"]),
            "totaal_gram": round(float(today_row["totaal_gram"]), 1),
        },
        "totaal": {
            "aantal": int(total_row["aantal"]),
            "totaal_gram": round(float(total_row["totaal_gram"]), 1),
            "gem_gram": round(float(total_row["gem_gram"]), 1),
        },
        "per_dag": per_dag,
        "piekuren": piekuren,
        "piekuur": {
            "label": f"{top_hour['uur']:02d}:00 - {(top_hour['uur'] + 1) % 24:02d}:00",
            "aantal": top_hour["aantal"],
        },
        "top_snackers": [
            {
                "persoon": r["persoon"],
                "aantal": int(r["aantal"]),
                "totaal_gram": round(float(r["totaal_gram"]), 1),
            }
            for r in snacker_rows
        ],
    }
