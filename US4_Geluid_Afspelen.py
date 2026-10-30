import sys
import time
from gpiozero import PWMOutputDevice

BUZZER_PIN = 18

def play_alert(pin: int = BUZZER_PIN, frequency: int = 2500, duration: float = 1.0):
  
    buzzer = PWMOutputDevice(pin, active_high=True, initial_value=0, frequency=frequency)
    try:
        buzzer.value = 0.5
        time.sleep(duration)
    finally:
        buzzer.value = 0
        buzzer.close()

if __name__ == "__main__":
    play_alert()
