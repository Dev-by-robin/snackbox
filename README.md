# Snackbox — Smart World Dashboard & Hall of Shame

Lokaal Flask + SQLite dashboard voor de **Snackbox** (Project Smart World — Ivar Dekker & Robin Korbee), ontworpen voor de Raspberry Pi in een **Retro Snackbar / Kantine** stijl.

## Live starten op de Raspberry Pi

```bash
pip install -r requirements.txt
export HX711_DOUT_PIN=5
export HX711_PD_SCK_PIN=6
export HX711_CAL_FACTOR=1.0
export BUZZER_PIN=18
python3 app.py
```

Open daarna `http://<ip-van-de-pi>:5000` (of `http://localhost:5000` lokaal) in het lokale netwerk.

De hardware-logica zit in `sensors/pi_hardware.py` (HX711 loadcell + Picamera2 + PWM passive buzzer) en slaat pakmomenten direct op in `data/snackbox.db` en foto's in `static/photos/`.

### Automatisch opstarten (systemd)

```bash
sudo cp scripts/snackbox.service /etc/systemd/system/
sudo systemctl enable --now snackbox.service
```

### SQLite direct uitlezen (US2 testscript)

```bash
python scripts/test_db.py
```
