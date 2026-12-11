"""Passieve buzzer met PWM via gpiozero (US4)."""

from __future__ import annotations

import threading
import time

import config


class Buzzer:
    def __init__(self, pin: int = config.BUZZER_PIN) -> None:
        from gpiozero import PWMOutputDevice  # type: ignore

        self.pwm = PWMOutputDevice(pin, initial_value=0, frequency=config.BUZZER_FREQ_LOW)
        self._thread = None

    def speel(self, duur: float | None = None) -> None:
        """Wisselt tussen 2 tonen. Duur en volume komen uit de instellingen."""
        duur = config.BUZZER_SECONDS if duur is None else duur
        self.pwm.value = 0.5 * config.BUZZER_VOLUME / 100  # 50% duty cycle = hardst
        einde = time.time() + duur
        hoog = False
        try:
            while time.time() < einde:
                self.pwm.frequency = config.BUZZER_FREQ_HIGH if hoog else config.BUZZER_FREQ_LOW
                hoog = not hoog
                time.sleep(config.BUZZER_SWITCH_SECONDS)
        finally:
            self.pwm.value = 0

    def speel_async(self, duur: float | None = None) -> None:
        """Geluid op de achtergrond, zodat het meten doorgaat."""
        if self._thread is not None and self._thread.is_alive():
            return  # klinkt al
        self._thread = threading.Thread(target=self.speel, args=(duur,), daemon=True, name="snackbox-buzzer")
        self._thread.start()

    def sluit(self) -> None:
        if self._thread is not None:
            self._thread.join(timeout=config.BUZZER_SECONDS + 1)
        self.pwm.value = 0
        self.pwm.close()
