# Snackbox — Smart World Dashboard & Hall of Shame

Lokaal Flask + SQLite dashboard voor de **Snackbox** (Project Smart World — Ivar Dekker & Robin Korbee), ontworpen voor de Raspberry Pi in een **Retro Snackbar / Kantine** stijl.

## Raspberry Pi

De hardware-logica zit in `sensors/`: `loadcell.py` (HX711), `camera.py` (Picamera2), `buzzer.py` (passieve buzzer via gpiozero), `detector.py` (pakmoment-detectie) en `pi_hardware.py` (zet alles aan elkaar en schrijft naar de database).

De loadcell wordt gepolld. Bij een pakmoment komt er een event in een queue, een aparte thread pakt dat op en doet de buzzer, de foto en de database. Zo blijft het meten doorlopen tijdens het fotograferen.

### Installeren

```bash
sudo apt update
sudo apt install -y python3-picamera2 --no-install-recommends
cd ~/snackbox
python3 -m venv --system-site-packages venv
source venv/bin/activate
pip install -r requirements.txt
```

`--system-site-packages` is nodig voor `picamera2`, `RPi.GPIO` en `gpiozero`. Die staan via apt op de Pi.

### Aansluiting (BCM)

| Onderdeel | Pin |
|---|---|
| HX711 VCC | 3.3V (pin 1) |
| HX711 GND | GND (pin 9) |
| HX711 DT | GPIO 5 (pin 29) |
| HX711 SCK | GPIO 6 (pin 31) |
| Buzzer + | GPIO 18 (pin 12) |
| Buzzer - | GND (pin 14) |
| Camera | CSI-poort |

### Eerst testen en kalibreren

```bash
python3 scripts/test_hardware.py --test camera --aantal 10
python3 scripts/test_hardware.py --test buzzer
python3 scripts/test_hardware.py --kalibreer        # 1 keer, wordt opgeslagen in data/kalibratie.json
python3 scripts/test_hardware.py --test loadcell
python3 scripts/test_hardware.py                    # alles samen zonder dashboard
```

Zonder `data/kalibratie.json` start de loadcell niet en staat de status op `niet-gekalibreerd`.

### Starten

```bash
python3 app.py
```

Open daarna `http://<ip-van-de-pi>:5000` in het lokale netwerk.

Instellingen staan in `config.py` en kunnen met environment variables aangepast worden, bijvoorbeeld `HX711_DOUT_PIN`, `HX711_PD_SCK_PIN`, `BUZZER_PIN` en `SNACKBOX_PHOTO_SIZE` (standaard `1640x1232`, het volledige beeld van Camera Module v2).

### Automatisch opstarten (systemd)

Pas in `scripts/snackbox.service` de gebruiker en het pad aan als die niet `pi` en `/home/pi/snackbox` zijn.

```bash
sudo cp scripts/snackbox.service /etc/systemd/system/
sudo systemctl enable --now snackbox.service
```

### SQLite direct uitlezen (US2 testscript)

```bash
python scripts/test_db.py
```

## Pi en dashboard op aparte machines

Standaard (`SNACKBOX_MODE=standalone`) draait alles op de Pi, zoals hierboven. Het kan ook gesplitst:

| Machine | Modus | Start | Service |
|---|---|---|---|
| Server (Debian) | `dashboard` | `app.py` | `scripts/snackbox-dashboard.service` |
| Raspberry Pi | `sensor` | `sensor_main.py` | `scripts/snackbox-sensor.service` |

De Pi slaat elk pakmoment eerst lokaal op en stuurt het daarna (met foto) naar de server. Is de server of het wifi weg, dan blijft alles lokaal staan en wordt het later alsnog verstuurd. De Pi heeft in deze modus geen eigen webserver.

De instellingen wijzig je alleen op de server (instellingenpagina of de buzzerknop op het dashboard). De Pi haalt ze elke sync-ronde op (standaard elke 5 seconden) en past ze meteen toe. Is de server weg, dan houdt de Pi de laatst bekende instellingen.

### Server (dashboard-modus)

```bash
cd /opt/snackbox
python3 -m venv /root/venv          # alleen de eerste keer
source /root/venv/bin/activate
pip install -r requirements.txt
python3 scripts/shared_key.py       # maakt de gedeelde sleutel en toont hem
SNACKBOX_MODE=dashboard SNACKBOX_PORT=80 python3 app.py   # als root, want poort 80
```

De server gebruikt geen sensor-libraries. Zorg dat de server een vast IP heeft. De dashboard-service gebruikt poort 80 (`SNACKBOX_PORT=80`, dus zonder poortnummer in de URL) en de venv in `/root/venv`. Poort 80 vereist root, daarom heeft de service geen `User=`. Pas de paden aan als jouw server anders is ingericht. De endpoints voor de Pi (`/api/ingest/...`) accepteren alleen verzoeken met de gedeelde sleutel; de server start niet zonder sleutel. Ze zijn bedoeld voor het lokale netwerk (geen port-forwarding).

### Pi (sensor-modus)

```bash
python3 scripts/shared_key.py --zet <sleutel van de server>   # eenmalig
SNACKBOX_MODE=sensor SNACKBOX_SERVER_URL=http://192.168.1.11 python3 sensor_main.py
```

De Pi start niet zonder sleutel. Weigert de server de sleutel, dan meldt de Pi dat in het log (`journalctl -u snackbox-sensor`) en probeert hij het elke minuut opnieuw; de pakmomenten blijven dan lokaal bewaard. Een nieuwe sleutel maak je met `python3 scripts/shared_key.py --nieuw` op de server; zet hem daarna opnieuw op de Pi en herstart beide services.

Technische instellingen (pinnen, kalibratie van de weegschaal, fotoformaat) blijven op de Pi zelf, in `config.py` en `data/`.

## Inloggen voor de instellingen

De instellingen, de CSV-export en het wissen van gegevens zijn alleen bereikbaar voor de beheerder. Het dashboard en de Hall of Shame blijven open.

Stel het wachtwoord in op de machine waar het dashboard draait (de Pi in `standalone`, de server in `dashboard`-modus):

```bash
python3 scripts/set_password.py
```

- Er is geen standaardwachtwoord: zolang je dit niet hebt gedaan, blijven de instellingen dicht.
- Het wachtwoord wordt alleen als hash opgeslagen in `data/admin_password`. Gebruik minstens 8 tekens.
- Je blijft 12 uur ingelogd (`SNACKBOX_SESSION_HOURS`). Na 5 foute pogingen is inloggen vanaf dat IP-adres 15 minuten geblokkeerd.
- Iedereen direct uitloggen: verwijder `data/secret_key` en herstart de service.
- Draait het dashboard achter https, zet dan `SNACKBOX_COOKIE_SECURE=1`.
