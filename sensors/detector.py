"""Pakmoment-detectie op basis van gewichtsmetingen (US1). Geen hardware nodig."""

from __future__ import annotations

import time

import config


class PakmomentDetector:
    """Kijkt of er iets gepakt, bijgevuld of alleen een hand in de bak gehouden is.

    Een gewicht telt pas als het STABILIZATION_SECONDS binnen STABLE_MARGIN_GRAMS gebleven is,
    anders telt het schudden van de bak ook als pakmoment.
    """

    def __init__(self, start_gewicht: float) -> None:
        self.baseline = start_gewicht
        self.max_afwijking = 0.0
        self._start = None
        self._min = 0.0
        self._max = 0.0
        self._som = 0.0
        self._n = 0

    def verwerk(self, gewicht: float, nu: float | None = None):
        """Geeft ('pakmoment', gram), ('bijgevuld', gram), ('hand', 0.0) of None terug."""
        nu = time.monotonic() if nu is None else nu
        self.max_afwijking = max(self.max_afwijking, abs(gewicht - self.baseline))

        # nieuwe stabiele reeks starten als het gewicht te ver verschilt
        if self._start is None or max(self._max, gewicht) - min(self._min, gewicht) > config.STABLE_MARGIN_GRAMS:
            self._start = nu
            self._min = self._max = self._som = gewicht
            self._n = 1
        else:
            self._min = min(self._min, gewicht)
            self._max = max(self._max, gewicht)
            self._som += gewicht
            self._n += 1

        if nu - self._start < config.STABILIZATION_SECONDS:
            return None

        nieuw = self._som / self._n
        verschil = nieuw - self.baseline
        uitkomst = None

        if verschil <= -config.MIN_GRAB_GRAMS:
            uitkomst = ("pakmoment", round(abs(verschil), 1))
        elif verschil >= config.MIN_GRAB_GRAMS:
            uitkomst = ("bijgevuld", round(verschil, 1))
        elif abs(verschil) <= config.STABLE_MARGIN_GRAMS and self.max_afwijking >= config.MIN_GRAB_GRAMS:
            uitkomst = ("hand", 0.0)

        if abs(verschil) >= config.MIN_GRAB_GRAMS or abs(verschil) <= config.STABLE_MARGIN_GRAMS:
            self.baseline = nieuw
            self.max_afwijking = 0.0

        return uitkomst
