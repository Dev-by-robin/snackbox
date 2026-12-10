"""Abstracte sensor-interface voor de Snackbox."""

from __future__ import annotations

from abc import ABC, abstractmethod


class SensorBackend(ABC):
    """Basisinterface voor Snackbox-sensoren (loadcell, camera, buzzer)."""

    @abstractmethod
    def start(self) -> None:
        """Start achtergrond-uitlezing van de sensoren."""

    @abstractmethod
    def stop(self) -> None:
        """Stop achtergrond-uitlezing netjes."""
