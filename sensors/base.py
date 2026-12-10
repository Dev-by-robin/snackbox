"""Abstracte sensor-interface zodat demo- en Raspberry Pi-hardware uitwisselbaar zijn."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class SensorBackend(ABC):
    """Basisinterface voor Snackbox-sensoren (loadcell, camera, buzzer)."""

    mode_name: str = "base"

    @abstractmethod
    def start(self) -> None:
        """Start achtergrond-uitlezing van de sensoren (indien van toepassing)."""

    @abstractmethod
    def stop(self) -> None:
        """Stop achtergrond-uitlezing netjes."""

    @abstractmethod
    def simulate_grab(self, gram: float | None = None, persoon: str = "Onbekend") -> dict[str, Any]:
        """Simuleer een geldig pakmoment (gewichtsafname >= 5g)."""

    @abstractmethod
    def simulate_hand_without_grab(self) -> dict[str, Any]:
        """Simuleer een hand in de bak zonder iets te pakken (US1: geen melding)."""

    @abstractmethod
    def simulate_refill(self, gram: float = 150.0) -> dict[str, Any]:
        """Simuleer het bijvullen van de snackbak (US1: geen melding, nieuw gewicht)."""
