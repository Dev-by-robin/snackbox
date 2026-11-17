# Snackbox — Smart World Dashboard & Hall of Shame

Lokaal Flask + SQLite dashboard voor de **Snackbox** (Project Smart World — Ivar Dekker & Robin Korbee), ontworpen voor de Raspberry Pi in een **Retro Snackbar / Kantine** stijl.

## Snel starten (Demo-modus op laptop of Pi zonder sensoren)

```bash
pip install -r requirements.txt
python app.py
```

Open daarna [http://localhost:5000](http://localhost:5000) (of `http://<ip-van-de-pi>:5000` in het lokale netwerk).

In demo-modus wordt de SQLite-database (`data/snackbox.db`) automatisch gevuld met realistische voorbeelden. Bovenaan staan knoppen om direct **Pakmoment**, **Hand zonder pakken** (US1) en **Bak bijvullen** (US1) te testen.

## Raspberry Pi sensoren koppelen (`SNACKBOX_MODE=pi`)

De hardware-logica zit in `sensors/pi_hardware.py` (HX711 loadcell + Picamera2 + PWM passive buzzer) en leest instellingen uit `config.py` of environment variables:

```bash
export SNACKBOX_MODE=pi
export HX711_DOUT_PIN=5
export HX711_PD_SCK_PIN=6
export HX711_CAL_FACTOR=1.0
export BUZZER_PIN=18
python3 app.py
```

### Automatisch opstarten (systemd)

```bash
sudo cp scripts/snackbox.service /etc/systemd/system/
sudo systemctl enable --now snackbox.service
```

### SQLite direct uitlezen (US2 testscript)

```bash
python scripts/test_db.py
```
