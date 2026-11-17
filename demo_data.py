"""Demo-data en retro-snapshot generator voor testen zonder Raspberry Pi hardware."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path

import config
import db

DEMO_SNACKERS = ["Ivar", "Robin", "Onbekend", "Sjon", "Alicia", "Parisa"]

RETRO_PALETTES = [
    ("#F2B705", "#D93829", "#1E1B18"),  # Mosterd + Ketchup
    ("#D93829", "#FAF3E3", "#1E1B18"),  # Ketchup + Room
    ("#2E7D5B", "#F2B705", "#1E1B18"),  # Augurk + Mosterd
    ("#E67E22", "#FAF3E3", "#1E1B18"),  # Frituursnack-oranje
]

SNACK_QUOTES = [
    "ALLEEN EEN KLEIN HANDJE!",
    "IK MOEST EVEN PROEVEN",
    "DIT WAS VOOR DE WETENSCHAP",
    "HET LAG ME AAN TE KIJKEN",
    "BIJNA LUNCHTIJD TOCH?",
    "NIEMAND DIE HET ZIET...",
]


def create_demo_snapshot(
    filename: str,
    gram: float,
    ts: datetime,
    persoon: str = "Onbekend",
) -> Path:
    """Genereer een speelse retro-kantine SVG-snapshot voor de Hall of Shame."""
    config.PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    target = config.PHOTOS_DIR / filename

    bg, accent, ink = random.choice(RETRO_PALETTES)
    quote = random.choice(SNACK_QUOTES)
    datum_str = ts.strftime("%d-%m-%Y")
    tijd_str = ts.strftime("%H:%M:%S")
    initial = (persoon[0] if persoon and persoon != "Onbekend" else "?").upper()

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300" width="400" height="300">
  <rect width="400" height="300" fill="#FAF3E3"/>
  <rect x="12" y="12" width="376" height="276" fill="{bg}" stroke="{ink}" stroke-width="4"/>
  <!-- Kantine-tegels / patroon -->
  <g opacity="0.14" stroke="{ink}" stroke-width="2">
    <line x1="12" y1="70" x2="388" y2="70"/>
    <line x1="12" y1="130" x2="388" y2="130"/>
    <line x1="12" y1="190" x2="388" y2="190"/>
    <line x1="106" y1="12" x2="106" y2="288"/>
    <line x1="200" y1="12" x2="200" y2="288"/>
    <line x1="294" y1="12" x2="294" y2="288"/>
  </g>
  <!-- Silhoutte / verdachte -->
  <circle cx="200" cy="122" r="46" fill="#FAF3E3" stroke="{ink}" stroke-width="4"/>
  <path d="M126 264 C126 202, 274 202, 274 264 Z" fill="#FAF3E3" stroke="{ink}" stroke-width="4"/>
  <text x="200" y="137" text-anchor="middle" font-family="monospace" font-size="42" font-weight="900" fill="{ink}">{initial}</text>
  <!-- Betrapt stempel -->
  <g transform="translate(268 42) rotate(11)">
    <rect x="-54" y="-18" width="108" height="34" rx="4" fill="#D93829" stroke="{ink}" stroke-width="3"/>
    <text x="0" y="5" text-anchor="middle" font-family="monospace" font-size="16" font-weight="900" fill="#FAF3E3">BETRAPT!</text>
  </g>
  <!-- Quote banner -->
  <rect x="26" y="218" width="348" height="32" fill="{accent}" stroke="{ink}" stroke-width="3"/>
  <text x="200" y="239" text-anchor="middle" font-family="monospace" font-size="13" font-weight="900" fill="{ink if accent != '#D93829' else '#FAF3E3'}">"{quote}"</text>
  <!-- Camera tijdstempel -->
  <rect x="22" y="22" width="176" height="26" fill="{ink}"/>
  <text x="30" y="40" font-family="monospace" font-size="12" font-weight="700" fill="#F2B705">CAM-01 {datum_str} {tijd_str}</text>
  <rect x="280" y="256" width="96" height="24" fill="{ink}"/>
  <text x="328" y="272" text-anchor="middle" font-family="monospace" font-size="13" font-weight="900" fill="#FAF3E3">-{gram:.1f}g</text>
</svg>
"""
    target.write_text(svg, encoding="utf-8")
    return target


def seed_if_empty() -> None:
    """Vul de database met realistische demo-pakmomenten als de DB nog leeg is."""
    if db.count_events() > 0:
        return

    now = datetime.now()
    # (dagen geleden, uur, minuut, gram, persoon)
    samples = [
        (6, 10, 42, 18.5, "Ivar"),
        (6, 15, 18, 34.0, "Robin"),
        (5, 13, 12, 22.0, "Onbekend"),
        (5, 16, 5, 41.5, "Sjon"),
        (4, 11, 20, 14.0, "Robin"),
        (4, 15, 44, 29.0, "Ivar"),
        (3, 10, 55, 19.5, "Alicia"),
        (3, 14, 30, 26.0, "Onbekend"),
        (2, 15, 10, 38.0, "Ivar"),
        (2, 19, 45, 24.5, "Parisa"),
        (1, 10, 15, 16.0, "Robin"),
        (1, 15, 33, 31.5, "Ivar"),
        (0, 9, 50, 21.0, "Robin"),
        (0, max(10, min(22, now.hour)), max(0, now.minute - 12), 27.5, "Onbekend"),
    ]

    for days_ago, hour, minute, gram, persoon in samples:
        ts = (now - timedelta(days=days_ago)).replace(
            hour=hour, minute=minute, second=random.randint(10, 52), microsecond=0
        )
        if ts > now:
            ts = now - timedelta(minutes=random.randint(5, 45))
        filename = f"demo_{ts.strftime('%Y%m%d_%H%M%S')}_{random.randint(100,999)}.svg"
        create_demo_snapshot(filename, gram, ts, persoon=persoon)
        db.log_pakmoment(gram=gram, foto_bestandsnaam=filename, timestamp=ts, persoon=persoon, is_demo=True)

    db.update_bak_status(
        huidig_gewicht=384.5,
        sensor_status="demo-actief",
        laatste_melding="Demo-modus: klaar voor simulatie of Pi-koppeling",
    )
