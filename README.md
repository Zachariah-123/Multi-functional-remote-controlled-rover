# Robot Remote Control — Raspberry Pi 4B

A Flask + Socket.IO web server for remotely controlling a robot with 4 DC motors and 6 servos, running on a Raspberry Pi 4B. Includes a browser-based control panel and test bench scripts for each hardware driver.

---

## Hardware

| Component | Role |
|-----------|------|
| Raspberry Pi 4B | Host / controller |
| L298N (×2) | DC motor driver (4 motors) |
| PCA9685 | 16-channel I2C PWM driver (6 servos) |

### Motor Layout (L298N — GPIO BCM)

| Motor | Position | IN pins | EN (PWM) pin |
|-------|----------|---------|--------------|
| A | Front Left | 17, 27 | 18 |
| B | Front Right | 22, 23 | 13 |
| C | Rear Left | 24, 25 | 12 |
| D | Rear Right | 5, 6 | 19 |

### Servo Layout (PCA9685 — I2C)

- **I2C pins:** SDA → GPIO2 (pin 3), SCL → GPIO3 (pin 5)
- **I2C address:** `0x40` (default)
- **Active servo channels:** 0 – 5 (all synced)
- **PWM frequency:** 50 Hz
- **Pulse range:** 500 µs – 2500 µs (SG90 / MG996R compatible)

---

## Files

```
app_single.py          # Main application — Flask server + web UI
L293Dtestbench.py      # Standalone test script for L298N DC motors
pca9685_testbench.py   # Standalone test script for PCA9685 servos
```

---

## Requirements

### Enable I2C on the Pi

```bash
sudo raspi-config        # Interface Options → I2C → Enable
sudo i2cdetect -y 1      # Verify PCA9685 shows up at 0x40
```

### Install Python dependencies

```bash
pip install flask flask-socketio \
            adafruit-circuitpython-pca9685 \
            adafruit-circuitpython-servokit \
            RPi.GPIO
```

---

## Running the Main App

```bash
python app_single.py
```

The server starts on `http://0.0.0.0:5000`. Open a browser on any device on the same network and navigate to:

```
http://<raspberry-pi-ip>:5000
```

> If hardware libraries are not found (e.g. running on a desktop), the app starts in **SIMULATION mode** — the UI works normally but no GPIO signals are sent.

---

## Web UI Controls

### Servo Panel (×6 synced)
- Slider to set angle from 0° to 180°
- Quick buttons: 0°, 90°, 180°
- **Auto Sweep** toggle — continuously sweeps all servos back and forth

### Motor Panel (×4 synced)
- Slider from −100% (full reverse) to +100% (full forward)
- Quick buttons: 25%, 50%, 75%, FULL
- **STOP MOTORS** button
- Live per-motor visualisation (FL, FR, RL, RR)

### Emergency Stop
- **⚠ EMERGENCY STOP** — halts all motors, centres servos, blocks further input
- **↺ RESET SYSTEM** — clears the E-Stop state and re-enables controls

### Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `W` | Motor speed +5% |
| `S` | Motor speed −5% |
| `A` | Servo angle −5° |
| `D` | Servo angle +5° |
| `Space` | Stop motors |
| `C` | Centre servos (90°) |
| `E` | Emergency stop |

---

## REST API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Serves the web control panel |
| `/api/state` | GET | Returns current system state as JSON |

### Socket.IO Events (client → server)

| Event | Payload | Description |
|-------|---------|-------------|
| `set_servo` | `{ angle: 0–180 }` | Set all servos to angle |
| `set_motor` | `{ speed: -100–100 }` | Set all motors to speed |
| `motor_stop` | — | Stop all motors |
| `servo_sweep` | `{ enabled: bool }` | Start/stop auto sweep |
| `emergency_stop` | — | Trigger E-Stop |
| `reset` | — | Reset system state |

### Socket.IO Events (server → client)

| Event | Payload | Description |
|-------|---------|-------------|
| `state_update` | State object | Broadcast on every state change |

---

## Test Bench Scripts

### L298N DC Motor Test (`L293Dtestbench.py`)

Runs a fixed sequence to verify motor wiring and direction:

1. Both motors forward at 50%
2. Both motors reverse at 50%
3. Motor A forward / Motor B reverse (pivot)
4. Speed ramp 0 → 100% (both forward)
5. Stop

> **Note:** This script uses a 2-motor setup on pins ENA=17, IN1=27, IN2=22, ENB=18, IN3=23, IN4=24 — different from the 4-motor layout in the main app. Adjust pins as needed.

```bash
python L293Dtestbench.py
```

### PCA9685 Servo Test (`pca9685_testbench.py`)

Interactive CLI for testing all 16 servo channels:

```bash
python pca9685_testbench.py
```

Or run a specific test directly:

```bash
python pca9685_testbench.py sweep 3    # Sweep channel 3
python pca9685_testbench.py wave       # Wave animation across all channels
python pca9685_testbench.py all        # Sequential test all channels
python pca9685_testbench.py centre     # Centre all servos
python pca9685_testbench.py release    # De-energise all servos
```

#### Interactive menu options

| Option | Action |
|--------|--------|
| 1 | Set a single channel to a specific angle |
| 2 | Sweep a single channel 0° → 180° → 0° |
| 3 | Sequential test across all 16 channels |
| 4 | Wave animation across all channels |
| 5 | Centre all servos (90°) |
| 6 | Zero all servos (0°) |
| 7 | Release all servos (PWM off) |
| q | Quit |

---

## Troubleshooting

**`WARN: Hardware libraries not found — running in SIMULATION mode`**
Install the required libraries (see Requirements) and run on the Raspberry Pi.

**PCA9685 not detected (`i2cdetect -y 1` shows nothing)**
Check SDA/SCL wiring, confirm I2C is enabled in `raspi-config`, and verify the servo power supply is connected.

**Motors spin in wrong direction**
Swap the IN1/IN2 (or IN3/IN4) pin assignments for that motor in `app_single.py`.

**Servos jitter or don't reach full range**
Adjust `PULSE_MIN_US` / `PULSE_MAX_US` in `pca9685_testbench.py` to match your servo's datasheet.
