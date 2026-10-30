from gpiozero import PWMOutputDevice
from time import sleep

buzzer = PWMOutputDevice(18, frequency=2000, initial_value=0)

try:
    while True:
        buzzer.frequency = 2000
        buzzer.value = 0.5
        sleep(0.5)

        buzzer.frequency = 3000
        buzzer.value = 0.5
        sleep(0.5)
except KeyboardInterrupt:
    buzzer.value = 0
