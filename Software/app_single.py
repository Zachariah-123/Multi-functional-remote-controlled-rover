#!/usr/bin/env python3
"""
Robot Remote Control Server
Raspberry Pi 4B | PCA9685 (6 Servos) + L298N (4 DC Motors)
All servos sync | All motors sync
"""

from flask import Flask, jsonify, request, Response
from flask_socketio import SocketIO, emit
import threading
import time
import logging

# ── Hardware imports (comment out for desktop testing) ──────────────────────
try:
    import RPi.GPIO as GPIO
    from adafruit_servokit import ServoKit
    import board
    import busio
    HARDWARE_AVAILABLE = True
    print("[INFO] Hardware libraries loaded.")
except ImportError:
    HARDWARE_AVAILABLE = False
    print("[WARN] Hardware libraries not found — running in SIMULATION mode.")

# ── Flask + SocketIO setup ───────────────────────────────────────────────────
app = Flask(__name__)
app.config["SECRET_KEY"] = "robotkey2025"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")
logging.basicConfig(level=logging.INFO)

# ── L298N GPIO Pin Mapping ───────────────────────────────────────────────────
# Motor A (Front Left)
IN1, IN2, ENA = 17, 27, 18
# Motor B (Front Right)
IN3, IN4, ENB = 22, 23, 13
# Motor C (Rear Left)
IN5, IN6, ENC = 24, 25, 12
# Motor D (Rear Right)
IN7, IN8, END = 5,   6, 19

MOTOR_PINS = [
    (IN1, IN2, ENA),
    (IN3, IN4, ENB),
    (IN5, IN6, ENC),
    (IN7, IN8, END),
]

# ── PCA9685 Servo channels (0–5) ─────────────────────────────────────────────
SERVO_CHANNELS = [0, 1, 2, 3, 4, 5]

# ── State ────────────────────────────────────────────────────────────────────
state = {
    "servo_angle": 90,        # degrees (all synced)
    "motor_speed": 0,         # -100 to +100 (negative = reverse)
    "motor_running": False,
    "servo_sweep": False,
    "emergency_stop": False,
}

pwm_motors = []
kit = None

# ── Hardware Init ─────────────────────────────────────────────────────────────
def init_hardware():
    global pwm_motors, kit

    if not HARDWARE_AVAILABLE:
        return

    GPIO.setmode(GPIO.BCM)
    GPIO.setwarnings(False)

    for (a, b, en) in MOTOR_PINS:
        GPIO.setup(a,  GPIO.OUT)
        GPIO.setup(b,  GPIO.OUT)
        GPIO.setup(en, GPIO.OUT)
        pwm = GPIO.PWM(en, 1000)
        pwm.start(0)
        pwm_motors.append((a, b, pwm))

    # PCA9685 via I2C
    i2c = busio.I2C(board.SCL, board.SDA)
    kit = ServoKit(channels=16, i2c=i2c)
    for ch in SERVO_CHANNELS:
        kit.servo[ch].actuation_range = 180
        kit.servo[ch].angle = 90

    logging.info("Hardware initialised.")

# ── Motor Control ─────────────────────────────────────────────────────────────
def set_motors(speed: int):
    """speed: -100 to +100. All 4 motors sync."""
    speed = max(-100, min(100, speed))
    state["motor_speed"] = speed

    if not HARDWARE_AVAILABLE:
        return

    duty = abs(speed)
    for (a, b, pwm) in pwm_motors:
        if speed > 0:
            GPIO.output(a, GPIO.HIGH)
            GPIO.output(b, GPIO.LOW)
        elif speed < 0:
            GPIO.output(a, GPIO.LOW)
            GPIO.output(b, GPIO.HIGH)
        else:
            GPIO.output(a, GPIO.LOW)
            GPIO.output(b, GPIO.LOW)
        pwm.ChangeDutyCycle(duty)

def stop_motors():
    set_motors(0)

# ── Servo Control ─────────────────────────────────────────────────────────────
def set_servos(angle: int):
    """angle: 0–180. All 6 servos sync."""
    angle = max(0, min(180, angle))
    state["servo_angle"] = angle

    if not HARDWARE_AVAILABLE:
        return

    for ch in SERVO_CHANNELS:
        kit.servo[ch].angle = angle

# ── Sweep Thread ──────────────────────────────────────────────────────────────
def sweep_thread():
    direction = 1
    angle = state["servo_angle"]
    while state["servo_sweep"] and not state["emergency_stop"]:
        angle += direction * 2
        if angle >= 180:
            angle = 180
            direction = -1
        elif angle <= 0:
            angle = 0
            direction = 1
        set_servos(angle)
        socketio.emit("state_update", get_state())
        time.sleep(0.02)

# ── Emergency Stop ────────────────────────────────────────────────────────────
def emergency_stop():
    state["emergency_stop"] = True
    state["servo_sweep"] = False
    stop_motors()
    set_servos(90)
    logging.warning("EMERGENCY STOP triggered.")

# ── State snapshot ────────────────────────────────────────────────────────────
def get_state():
    return {
        "servo_angle":   state["servo_angle"],
        "motor_speed":   state["motor_speed"],
        "servo_sweep":   state["servo_sweep"],
        "emergency_stop": state["emergency_stop"],
        "hw": HARDWARE_AVAILABLE,
    }

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Robot Remote Control</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.7.5/socket.io.min.js"></script>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Share+Tech+Mono&family=Orbitron:wght@400;700;900&display=swap');

  :root {
    --bg:        #080c10;
    --panel:     #0d1520;
    --border:    #1a3a5c;
    --accent:    #00d4ff;
    --accent2:   #ff6b35;
    --danger:    #ff2244;
    --success:   #00ff88;
    --warn:      #ffd600;
    --text:      #c8e6ff;
    --dim:       #3a5a7a;
    --glow:      0 0 12px #00d4ff55;
    --glow2:     0 0 18px #ff6b3566;
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    background: var(--bg);
    color: var(--text);
    font-family: 'Share Tech Mono', monospace;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 20px 16px 40px;
    background-image:
      radial-gradient(ellipse 80% 40% at 50% 0%, #0a2040 0%, transparent 70%),
      repeating-linear-gradient(0deg, transparent, transparent 39px, #0d1a2a 39px, #0d1a2a 40px),
      repeating-linear-gradient(90deg, transparent, transparent 39px, #0d1a2a 39px, #0d1a2a 40px);
  }

  /* ── Header ── */
  header {
    text-align: center;
    margin-bottom: 24px;
    width: 100%;
    max-width: 860px;
  }
  header h1 {
    font-family: 'Orbitron', sans-serif;
    font-weight: 900;
    font-size: clamp(1.4rem, 4vw, 2.2rem);
    color: var(--accent);
    text-shadow: 0 0 20px var(--accent), 0 0 40px #00d4ff44;
    letter-spacing: 0.1em;
    text-transform: uppercase;
  }
  header p {
    font-size: 0.75rem;
    color: var(--dim);
    margin-top: 4px;
    letter-spacing: 0.15em;
  }

  /* ── Status bar ── */
  #statusbar {
    display: flex;
    gap: 16px;
    flex-wrap: wrap;
    justify-content: center;
    margin-bottom: 20px;
    font-size: 0.72rem;
    letter-spacing: 0.08em;
  }
  .badge {
    background: var(--panel);
    border: 1px solid var(--border);
    padding: 4px 12px;
    border-radius: 2px;
  }
  .badge span { color: var(--accent); }
  #hw-badge span { color: var(--warn); }
  #hw-badge.live span { color: var(--success); }

  /* ── Grid layout ── */
  .grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
    width: 100%;
    max-width: 860px;
  }
  @media (max-width: 600px) {
    .grid { grid-template-columns: 1fr; }
  }

  /* ── Panel ── */
  .panel {
    background: var(--panel);
    border: 1px solid var(--border);
    padding: 20px;
    position: relative;
    overflow: hidden;
  }
  .panel::before {
    content: '';
    position: absolute;
    inset: 0 0 auto 0;
    height: 2px;
    background: linear-gradient(90deg, transparent, var(--accent), transparent);
    opacity: 0.6;
  }
  .panel.motor-panel::before {
    background: linear-gradient(90deg, transparent, var(--accent2), transparent);
  }
  .panel-title {
    font-family: 'Orbitron', sans-serif;
    font-size: 0.7rem;
    letter-spacing: 0.2em;
    color: var(--accent);
    text-transform: uppercase;
    margin-bottom: 18px;
  }
  .motor-panel .panel-title { color: var(--accent2); }

  /* ── Servo Visualiser ── */
  #servo-vis {
    display: flex;
    gap: 6px;
    justify-content: center;
    margin-bottom: 16px;
  }
  .servo-bar-wrap {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
  }
  .servo-label { font-size: 0.6rem; color: var(--dim); }
  .servo-bar-bg {
    width: 22px;
    height: 80px;
    background: #0a1520;
    border: 1px solid var(--border);
    position: relative;
    border-radius: 2px;
    overflow: hidden;
  }
  .servo-bar-fill {
    position: absolute;
    bottom: 0;
    left: 0;
    right: 0;
    background: linear-gradient(180deg, var(--accent), #004466);
    box-shadow: 0 0 8px var(--accent);
    transition: height 0.15s ease;
  }

  /* ── Angle Display ── */
  .angle-display {
    text-align: center;
    margin-bottom: 16px;
  }
  .angle-num {
    font-family: 'Orbitron', sans-serif;
    font-size: 2.4rem;
    font-weight: 700;
    color: var(--accent);
    text-shadow: var(--glow);
    line-height: 1;
  }
  .angle-unit { font-size: 0.7rem; color: var(--dim); margin-top: 2px; }

  /* ── Slider ── */
  .slider-row { display: flex; align-items: center; gap: 10px; }
  .slider-label { font-size: 0.65rem; color: var(--dim); width: 22px; text-align: center; }
  input[type=range] {
    flex: 1;
    -webkit-appearance: none;
    appearance: none;
    height: 4px;
    border-radius: 2px;
    background: var(--border);
    outline: none;
    cursor: pointer;
  }
  input[type=range].servo-slider::-webkit-slider-thumb {
    -webkit-appearance: none;
    width: 18px; height: 18px;
    border-radius: 50%;
    background: var(--accent);
    box-shadow: 0 0 8px var(--accent);
    cursor: pointer;
  }
  input[type=range].motor-slider::-webkit-slider-thumb {
    -webkit-appearance: none;
    width: 18px; height: 18px;
    border-radius: 50%;
    background: var(--accent2);
    box-shadow: 0 0 8px var(--accent2);
    cursor: pointer;
  }
  input[type=range].motor-slider {
    background: linear-gradient(90deg, var(--danger) 0%, var(--border) 50%, var(--success) 100%);
  }

  /* ── Sweep toggle ── */
  .toggle-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 16px;
    font-size: 0.72rem;
    color: var(--dim);
  }
  .toggle {
    position: relative;
    width: 44px; height: 22px;
    cursor: pointer;
  }
  .toggle input { display: none; }
  .toggle-track {
    position: absolute;
    inset: 0;
    background: #1a2a3a;
    border: 1px solid var(--border);
    border-radius: 11px;
    transition: background 0.2s;
  }
  .toggle-thumb {
    position: absolute;
    top: 3px; left: 3px;
    width: 14px; height: 14px;
    background: var(--dim);
    border-radius: 50%;
    transition: transform 0.2s, background 0.2s;
  }
  .toggle input:checked ~ .toggle-track { background: #003344; border-color: var(--accent); }
  .toggle input:checked ~ .toggle-thumb {
    transform: translateX(22px);
    background: var(--accent);
    box-shadow: 0 0 6px var(--accent);
  }

  /* ── Motor visualiser ── */
  #motor-vis {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    margin-bottom: 16px;
  }
  .motor-cell {
    background: #0a1520;
    border: 1px solid var(--border);
    padding: 8px;
    text-align: center;
    font-size: 0.6rem;
    color: var(--dim);
    position: relative;
    overflow: hidden;
  }
  .motor-cell-fill {
    position: absolute;
    bottom: 0; left: 0; right: 0;
    background: linear-gradient(180deg, var(--accent2), #331500);
    box-shadow: 0 0 8px var(--accent2);
    transition: height 0.15s ease;
    opacity: 0.7;
  }
  .motor-cell-fill.reverse {
    background: linear-gradient(0deg, var(--danger), #330010);
    box-shadow: 0 0 8px var(--danger);
  }
  .motor-cell-label {
    position: relative;
    z-index: 1;
    font-family: 'Orbitron', sans-serif;
    font-size: 0.55rem;
    margin-bottom: 2px;
  }
  .motor-cell-val {
    position: relative;
    z-index: 1;
    font-size: 0.75rem;
    color: var(--text);
  }

  /* ── Speed display ── */
  .speed-display {
    text-align: center;
    margin-bottom: 16px;
  }
  .speed-num {
    font-family: 'Orbitron', sans-serif;
    font-size: 2.4rem;
    font-weight: 700;
    color: var(--accent2);
    text-shadow: var(--glow2);
    line-height: 1;
  }
  .speed-dir {
    font-size: 0.65rem;
    margin-top: 4px;
    letter-spacing: 0.15em;
  }

  /* ── Buttons ── */
  .btn-row {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-top: 14px;
  }
  .btn {
    flex: 1;
    min-width: 80px;
    padding: 10px 6px;
    font-family: 'Orbitron', sans-serif;
    font-size: 0.62rem;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    border: 1px solid var(--border);
    background: transparent;
    color: var(--text);
    cursor: pointer;
    transition: all 0.15s;
  }
  .btn:hover { background: #1a2a3a; }
  .btn.primary {
    border-color: var(--accent);
    color: var(--accent);
  }
  .btn.primary:hover { background: #00d4ff22; box-shadow: var(--glow); }
  .btn.orange {
    border-color: var(--accent2);
    color: var(--accent2);
  }
  .btn.orange:hover { background: #ff6b3522; box-shadow: var(--glow2); }
  .btn.stop-btn {
    border-color: var(--danger);
    color: var(--danger);
  }
  .btn.stop-btn:hover { background: #ff224422; }

  /* ── Emergency Stop ── */
  #estop-panel {
    grid-column: 1 / -1;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 10px;
  }
  #estop-btn {
    width: 100%;
    max-width: 860px;
    padding: 18px;
    background: #1a0008;
    border: 2px solid var(--danger);
    color: var(--danger);
    font-family: 'Orbitron', sans-serif;
    font-size: 1rem;
    font-weight: 900;
    letter-spacing: 0.2em;
    cursor: pointer;
    text-transform: uppercase;
    transition: all 0.15s;
    box-shadow: 0 0 20px #ff224433;
    animation: pulse-danger 2s ease-in-out infinite;
  }
  #estop-btn:hover { background: #ff224422; box-shadow: 0 0 40px #ff224466; }
  @keyframes pulse-danger {
    0%, 100% { box-shadow: 0 0 12px #ff224433; }
    50%       { box-shadow: 0 0 28px #ff224466; }
  }
  #estop-btn.triggered {
    background: var(--danger);
    color: #fff;
    animation: none;
  }

  #reset-btn {
    padding: 10px 32px;
    background: transparent;
    border: 1px solid var(--success);
    color: var(--success);
    font-family: 'Orbitron', sans-serif;
    font-size: 0.65rem;
    letter-spacing: 0.15em;
    cursor: pointer;
    text-transform: uppercase;
    display: none;
  }
  #reset-btn.visible { display: block; }

  /* ── Keyboard hint ── */
  .key-hints {
    grid-column: 1 / -1;
    font-size: 0.62rem;
    color: var(--dim);
    text-align: center;
    letter-spacing: 0.08em;
    border-top: 1px solid var(--border);
    padding-top: 14px;
    line-height: 1.8;
  }
  kbd {
    background: #0d1a2a;
    border: 1px solid var(--border);
    padding: 1px 6px;
    font-family: 'Share Tech Mono', monospace;
    font-size: 0.62rem;
    color: var(--accent);
  }
</style>
</head>
<body>

<header>
  <h1>⚡ Robot Remote Control</h1>
  <p>RASPBERRY PI 4B &nbsp;|&nbsp; PCA9685 × 6 SERVOS &nbsp;|&nbsp; L298N × 4 MOTORS</p>
</header>

<div id="statusbar">
  <div class="badge" id="hw-badge">HW: <span id="hw-val">CHECKING…</span></div>
  <div class="badge">SERVO: <span id="sb-angle">90°</span></div>
  <div class="badge">MOTOR: <span id="sb-speed">0%</span></div>
  <div class="badge">SWEEP: <span id="sb-sweep">OFF</span></div>
</div>

<div class="grid">

  <!-- ── SERVO PANEL ── -->
  <div class="panel">
    <div class="panel-title">⬡ Servo Array (×6 Synced)</div>

    <div id="servo-vis">
      <div class="servo-bar-wrap">
        <div class="servo-bar-bg"><div class="servo-bar-fill" id="sb0"></div></div>
        <div class="servo-label">S1</div>
      </div>
      <div class="servo-bar-wrap">
        <div class="servo-bar-bg"><div class="servo-bar-fill" id="sb1"></div></div>
        <div class="servo-label">S2</div>
      </div>
      <div class="servo-bar-wrap">
        <div class="servo-bar-bg"><div class="servo-bar-fill" id="sb2"></div></div>
        <div class="servo-label">S3</div>
      </div>
      <div class="servo-bar-wrap">
        <div class="servo-bar-bg"><div class="servo-bar-fill" id="sb3"></div></div>
        <div class="servo-label">S4</div>
      </div>
      <div class="servo-bar-wrap">
        <div class="servo-bar-bg"><div class="servo-bar-fill" id="sb4"></div></div>
        <div class="servo-label">S5</div>
      </div>
      <div class="servo-bar-wrap">
        <div class="servo-bar-bg"><div class="servo-bar-fill" id="sb5"></div></div>
        <div class="servo-label">S6</div>
      </div>
    </div>

    <div class="angle-display">
      <div class="angle-num" id="angle-display">90</div>
      <div class="angle-unit">DEGREES</div>
    </div>

    <div class="slider-row">
      <span class="slider-label">0°</span>
      <input type="range" id="servo-slider" class="servo-slider"
             min="0" max="180" value="90" step="1"/>
      <span class="slider-label">180°</span>
    </div>

    <div class="btn-row">
      <button class="btn primary" onclick="setServo(0)">0°</button>
      <button class="btn primary" onclick="setServo(45)">45°</button>
      <button class="btn primary" onclick="setServo(90)">CENTER</button>
      <button class="btn primary" onclick="setServo(135)">135°</button>
      <button class="btn primary" onclick="setServo(180)">180°</button>
    </div>

    <div class="toggle-row">
      <span>AUTO SWEEP</span>
      <label class="toggle">
        <input type="checkbox" id="sweep-toggle"/>
        <div class="toggle-track"></div>
        <div class="toggle-thumb"></div>
      </label>
    </div>
  </div>

  <!-- ── MOTOR PANEL ── -->
  <div class="panel motor-panel">
    <div class="panel-title">⬡ Motor Array (×4 Synced)</div>

    <div id="motor-vis">
      <div class="motor-cell">
        <div class="motor-cell-fill" id="mf0"></div>
        <div class="motor-cell-label">FL</div>
        <div class="motor-cell-val" id="mv0">0%</div>
      </div>
      <div class="motor-cell">
        <div class="motor-cell-fill" id="mf1"></div>
        <div class="motor-cell-label">FR</div>
        <div class="motor-cell-val" id="mv1">0%</div>
      </div>
      <div class="motor-cell">
        <div class="motor-cell-fill" id="mf2"></div>
        <div class="motor-cell-label">RL</div>
        <div class="motor-cell-val" id="mv2">0%</div>
      </div>
      <div class="motor-cell">
        <div class="motor-cell-fill" id="mf3"></div>
        <div class="motor-cell-label">RR</div>
        <div class="motor-cell-val" id="mv3">0%</div>
      </div>
    </div>

    <div class="speed-display">
      <div class="speed-num" id="speed-display">0</div>
      <div class="speed-dir" id="speed-dir" style="color:var(--dim)">STOPPED</div>
    </div>

    <div class="slider-row">
      <span class="slider-label" style="color:var(--danger)">REV</span>
      <input type="range" id="motor-slider" class="motor-slider"
             min="-100" max="100" value="0" step="1"/>
      <span class="slider-label" style="color:var(--success)">FWD</span>
    </div>

    <div class="btn-row">
      <button class="btn orange" onclick="setMotor(25)">25%</button>
      <button class="btn orange" onclick="setMotor(50)">50%</button>
      <button class="btn orange" onclick="setMotor(75)">75%</button>
      <button class="btn orange" onclick="setMotor(100)">FULL</button>
    </div>
    <div class="btn-row">
      <button class="btn stop-btn" onclick="motorStop()">■ STOP MOTORS</button>
      <button class="btn" onclick="setMotor(-50)">50% REV</button>
    </div>
  </div>

  <!-- ── EMERGENCY STOP ── -->
  <div id="estop-panel">
    <button id="estop-btn" onclick="triggerEstop()">
      ⚠ EMERGENCY STOP
    </button>
    <button id="reset-btn" onclick="triggerReset()">↺ RESET SYSTEM</button>
  </div>

  <!-- ── Keyboard hints ── -->
  <div class="key-hints">
    <kbd>W</kbd> Forward &nbsp; <kbd>S</kbd> Reverse &nbsp;
    <kbd>A</kbd> Servo − &nbsp; <kbd>D</kbd> Servo + &nbsp;
    <kbd>Space</kbd> Stop Motors &nbsp; <kbd>C</kbd> Centre Servos &nbsp;
    <kbd>E</kbd> E-Stop
  </div>

</div><!-- end grid -->

<script>
const socket = io();
let blocked = false;

// ── State sync ────────────────────────────────────────────────────────────
socket.on('state_update', s => {
  blocked = s.emergency_stop;

  // HW badge
  const hwBadge = document.getElementById('hw-badge');
  document.getElementById('hw-val').textContent = s.hw ? 'LIVE' : 'SIMULATION';
  hwBadge.classList.toggle('live', s.hw);

  // Servo
  const a = s.servo_angle;
  document.getElementById('servo-slider').value = a;
  document.getElementById('angle-display').textContent = a;
  document.getElementById('sb-angle').textContent = a + '°';
  const pct = (a / 180) * 100;
  for (let i = 0; i < 6; i++) {
    document.getElementById('sb' + i).style.height = pct + '%';
  }

  // Sweep
  document.getElementById('sweep-toggle').checked = s.servo_sweep;
  document.getElementById('sb-sweep').textContent = s.servo_sweep ? 'ON' : 'OFF';

  // Motor
  const sp = s.motor_speed;
  document.getElementById('motor-slider').value = sp;
  document.getElementById('speed-display').textContent = Math.abs(sp);
  document.getElementById('sb-speed').textContent = sp + '%';
  const dir = document.getElementById('speed-dir');
  if (sp > 0) { dir.textContent = 'FORWARD'; dir.style.color = 'var(--success)'; }
  else if (sp < 0) { dir.textContent = 'REVERSE'; dir.style.color = 'var(--danger)'; }
  else { dir.textContent = 'STOPPED'; dir.style.color = 'var(--dim)'; }

  for (let i = 0; i < 4; i++) {
    const fill = document.getElementById('mf' + i);
    const val  = document.getElementById('mv' + i);
    const h    = (Math.abs(sp) / 100) * 100;
    fill.style.height = h + '%';
    fill.classList.toggle('reverse', sp < 0);
    val.textContent = sp + '%';
  }

  // E-Stop
  const btn = document.getElementById('estop-btn');
  const rst = document.getElementById('reset-btn');
  btn.classList.toggle('triggered', s.emergency_stop);
  btn.textContent = s.emergency_stop ? '⛔ SYSTEM HALTED' : '⚠ EMERGENCY STOP';
  rst.classList.toggle('visible', s.emergency_stop);
});

// ── Controls ──────────────────────────────────────────────────────────────
function setServo(angle) {
  if (blocked) return;
  socket.emit('set_servo', { angle });
}
function setMotor(speed) {
  if (blocked) return;
  socket.emit('set_motor', { speed });
}
function motorStop() {
  socket.emit('motor_stop');
}
function triggerEstop() {
  socket.emit('emergency_stop');
}
function triggerReset() {
  socket.emit('reset');
}

// Sliders
document.getElementById('servo-slider').addEventListener('input', e => {
  setServo(parseInt(e.target.value));
});
document.getElementById('motor-slider').addEventListener('input', e => {
  setMotor(parseInt(e.target.value));
});
document.getElementById('motor-slider').addEventListener('change', e => {
  // Snap to 0 when released near centre
  if (Math.abs(parseInt(e.target.value)) < 5) motorStop();
});

// Sweep toggle
document.getElementById('sweep-toggle').addEventListener('change', e => {
  socket.emit('servo_sweep', { enabled: e.target.checked });
});

// ── Keyboard ──────────────────────────────────────────────────────────────
const STEP_M = 5, STEP_S = 5;
let motorSpeed = 0, servoAngle = 90;

socket.on('state_update', s => {
  motorSpeed  = s.motor_speed;
  servoAngle  = s.servo_angle;
});

document.addEventListener('keydown', e => {
  if (['INPUT','TEXTAREA'].includes(e.target.tagName)) return;
  switch(e.key.toLowerCase()) {
    case 'w': setMotor(Math.min(100, motorSpeed + STEP_M)); break;
    case 's': setMotor(Math.max(-100, motorSpeed - STEP_M)); break;
    case 'a': setServo(Math.max(0, servoAngle - STEP_S)); break;
    case 'd': setServo(Math.min(180, servoAngle + STEP_S)); break;
    case ' ': e.preventDefault(); motorStop(); break;
    case 'c': setServo(90); break;
    case 'e': triggerEstop(); break;
  }
});
</script>
</body>
</html>
"""

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return Response(HTML_PAGE, mimetype="text/html")

@app.route("/api/state")
def api_state():
    return jsonify(get_state())

# ── SocketIO Events ───────────────────────────────────────────────────────────
@socketio.on("connect")
def on_connect():
    emit("state_update", get_state())
    logging.info("Client connected.")

@socketio.on("set_servo")
def on_set_servo(data):
    if state["emergency_stop"]:
        return
    angle = int(data.get("angle", 90))
    state["servo_sweep"] = False
    set_servos(angle)
    socketio.emit("state_update", get_state())

@socketio.on("set_motor")
def on_set_motor(data):
    if state["emergency_stop"]:
        return
    speed = int(data.get("speed", 0))
    set_motors(speed)
    socketio.emit("state_update", get_state())

@socketio.on("motor_stop")
def on_motor_stop():
    stop_motors()
    socketio.emit("state_update", get_state())

@socketio.on("servo_sweep")
def on_servo_sweep(data):
    if state["emergency_stop"]:
        return
    enabled = bool(data.get("enabled", False))
    state["servo_sweep"] = enabled
    if enabled:
        t = threading.Thread(target=sweep_thread, daemon=True)
        t.start()
    socketio.emit("state_update", get_state())

@socketio.on("emergency_stop")
def on_emergency_stop():
    emergency_stop()
    socketio.emit("state_update", get_state())

@socketio.on("reset")
def on_reset():
    state["emergency_stop"] = False
    state["servo_sweep"] = False
    stop_motors()
    set_servos(90)
    socketio.emit("state_update", get_state())

# ── Main ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    init_hardware()
    try:
        socketio.run(app, host="0.0.0.0", port=5000, debug=False)
    finally:
        if HARDWARE_AVAILABLE:
            stop_motors()
            GPIO.cleanup()
