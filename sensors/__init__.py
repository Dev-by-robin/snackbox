"""Sensor-fabriek voor de Snackbox."""

from __future__ import annotations

import config
from sensors.base import NullBackend, SensorBackend


def create_sensor_backend() -> SensorBackend:
    """Geef de juiste backend terug: zonder hardware in dashboard-modus, anders de Raspberry Pi-hardware."""
    if config.MODE == "dashboard":
        return NullBackend()
    from sensors.pi_hardware import PiHardwareBackend  # pas hier importeren, zodat de server geen Pi-libs nodig heeft
    return PiHardwareBackend()
