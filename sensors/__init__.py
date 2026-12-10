"""Sensor-fabriek voor de Snackbox."""

from __future__ import annotations

import config
from sensors.base import SensorBackend
from sensors.mock_sensor import MockSensorBackend
from sensors.pi_hardware import PiHardwareBackend


def create_sensor_backend() -> SensorBackend:
    """Kies demo- of Raspberry Pi-hardware backend op basis van config.SENSOR_MODE."""
    if config.SENSOR_MODE == "pi":
        return PiHardwareBackend()
    return MockSensorBackend()
