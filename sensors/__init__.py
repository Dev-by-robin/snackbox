"""Sensor-fabriek voor de Snackbox."""

from __future__ import annotations

from sensors.base import SensorBackend
from sensors.pi_hardware import PiHardwareBackend


def create_sensor_backend() -> SensorBackend:
    """Initialiseer de live Raspberry Pi-hardware backend."""
    return PiHardwareBackend()
