#!/usr/bin/env python3
"""
PCA9685 + Raspberry Pi 4B — Servo Test Bench
=============================================
Requirements:
    pip install adafruit-circuitpython-pca9685 adafruit-circuitpython-servokit RPi.GPIO

Hardware:
    - PCA9685 SDA → RPi GPIO2 (pin 3)
    - PCA9685 SCL → RPi GPIO3 (pin 5)
    - PCA9685 VCC → RPi 3.3V (pin 1) or 5V (pin 2)
    - PCA9685 GND → RPi GND  (pin 6)
    - PCA9685 V+  → External 5–6V servo power supply (GND shared with RPi)

Enable I2C:
    sudo raspi-config → Interface Options → I2C → Enable
    sudo i2cdetect -y 1   # should show 0x40
"""

import time
import sys

try:
    from adafruit_servokit import ServoKit
    import board
    import busio
except ImportError:
    print("Missing libraries. Run:")
    print("  pip install adafruit-circuitpython-pca9685 adafruit-circuitpython-servokit")
    sys.exit(1)

# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
NUM_CHANNELS    = 16          # PCA9685 has 16 channels
I2C_ADDRESS     = 0x40        # Default PCA9685 address (check with i2cdetect)
SERVO_FREQ_HZ   = 50          # Standard servo PWM frequency

# Servo pulse-width limits (microseconds) — adjust per servo datasheet
# Common: SG90 min=500, max=2400  |  MG996R min=500, max=2500
PULSE_MIN_US    = 500
PULSE_MAX_US    = 2500

# Active channels for the test bench (0-15)
ACTIVE_CHANNELS = list(range(16))

# ──────────────────────────────────────────────
# Initialise
# ──────────────────────────────────────────────
def init_kit():
    kit = ServoKit(
        channels=NUM_CHANNELS,
        address=I2C_ADDRESS,
        frequency=SERVO_FREQ_HZ
    )
    # Apply pulse range to every channel
    for ch in ACTIVE_CHANNELS:
        kit.servo[ch].set_pulse_width_range(PULSE_MIN_US, PULSE_MAX_US)
    print(f"[OK] PCA9685 initialised at 0x{I2C_ADDRESS:02X}, {SERVO_FREQ_HZ} Hz")
    return kit


# ──────────────────────────────────────────────
# Movement helpers
# ──────────────────────────────────────────────
def set_angle(kit, channel: int, angle: float):
    """Move a single servo to angle (0–180°)."""
    angle = max(0.0, min(180.0, angle))
    kit.servo[channel].angle = angle


def sweep(kit, channel: int, start: float = 0, end: float = 180,
          step: float = 1, delay: float = 0.01):
    """Sweep a servo from start to end angle."""
    angles = (
        [start + i * step for i in range(int(abs(end - start) / step) + 1)]
        if end > start else
        [start - i * step for i in range(int(abs(end - start) / step) + 1)]
    )
    for a in angles:
        set_angle(kit, channel, a)
        time.sleep(delay)


def center_all(kit):
    """Move all servos to 90°."""
    for ch in ACTIVE_CHANNELS:
        set_angle(kit, ch, 90)
    print("[OK] All servos centred at 90°")


def zero_all(kit):
    """Move all servos to 0°."""
    for ch in ACTIVE_CHANNELS:
        set_angle(kit, ch, 0)
    print("[OK] All servos at 0°")


def release_all(kit):
    """De-energise all servos (set throttle to None)."""
    for ch in ACTIVE_CHANNELS:
        kit.servo[ch].angle = None
    print("[OK] All servos released (PWM off)")


# ──────────────────────────────────────────────
# Test routines
# ──────────────────────────────────────────────
def test_single_channel(kit, channel: int):
    print(f"\n=== Single-channel test: CH{channel} ===")
    for angle in [0, 45, 90, 135, 180]:
        print(f"  → {angle}°")
        set_angle(kit, channel, angle)
        time.sleep(0.5)
    set_angle(kit, channel, 90)
    print("  → back to 90°")


def test_sweep_channel(kit, channel: int, delay: float = 0.01):
    print(f"\n=== Sweep test: CH{channel} ===")
    print("  0° → 180°")
    sweep(kit, channel, 0, 180, step=1, delay=delay)
    print("  180° → 0°")
    sweep(kit, channel, 180, 0, step=1, delay=delay)
    set_angle(kit, channel, 90)
    print("  Done, centred at 90°")


def test_all_channels(kit):
    print("\n=== All channels sequential test ===")
    for ch in ACTIVE_CHANNELS:
        print(f"  CH{ch:02d}: 0° → 90° → 180°")
        set_angle(kit, ch, 0);   time.sleep(0.2)
        set_angle(kit, ch, 90);  time.sleep(0.2)
        set_angle(kit, ch, 180); time.sleep(0.2)
        set_angle(kit, ch, 90)
    print("  Done")


def test_wave(kit, delay: float = 0.05):
    """Phase-shifted wave across all channels."""
    print("\n=== Wave across all channels (Ctrl+C to stop) ===")
    import math
    t = 0.0
    try:
        while True:
            for ch in ACTIVE_CHANNELS:
                phase = ch * (2 * math.pi / NUM_CHANNELS)
                angle = 90 + 85 * math.sin(t + phase)
                set_angle(kit, ch, angle)
            t += 0.05
            time.sleep(delay)
    except KeyboardInterrupt:
        center_all(kit)
        print("\n  Wave stopped, all centred")


# ──────────────────────────────────────────────
# Interactive CLI
# ──────────────────────────────────────────────
MENU = """
╔══════════════════════════════════════════╗
║     PCA9685 Servo Test Bench — RPi4B     ║
╠══════════════════════════════════════════╣
║  1. Set single channel angle             ║
║  2. Sweep single channel                 ║
║  3. Test all channels (seq)              ║
║  4. Wave animation (all channels)        ║
║  5. Centre all  (→ 90°)                  ║
║  6. Zero all    (→ 0°)                   ║
║  7. Release all (PWM off)                ║
║  q. Quit                                 ║
╚══════════════════════════════════════════╝
"""

def interactive(kit):
    print(MENU)
    while True:
        try:
            choice = input("Choice: ").strip().lower()
        except (KeyboardInterrupt, EOFError):
            break

        if choice == "1":
            ch = int(input("  Channel (0-15): "))
            ang = float(input("  Angle (0-180): "))
            set_angle(kit, ch, ang)
            print(f"  CH{ch} → {ang}°")

        elif choice == "2":
            ch = int(input("  Channel (0-15): "))
            test_sweep_channel(kit, ch)

        elif choice == "3":
            test_all_channels(kit)

        elif choice == "4":
            test_wave(kit)

        elif choice == "5":
            center_all(kit)

        elif choice == "6":
            zero_all(kit)

        elif choice == "7":
            release_all(kit)

        elif choice in ("q", "quit", "exit"):
            break

        else:
            print("  Invalid option")

    release_all(kit)
    print("Goodbye!")


# ──────────────────────────────────────────────
# Entry point
# ──────────────────────────────────────────────
if __name__ == "__main__":
    kit = init_kit()

    # Quick sanity: centre everything on start
    center_all(kit)
    time.sleep(0.5)

    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "sweep" and len(sys.argv) > 2:
            test_sweep_channel(kit, int(sys.argv[2]))
        elif cmd == "wave":
            test_wave(kit)
        elif cmd == "all":
            test_all_channels(kit)
        elif cmd == "centre":
            center_all(kit)
        elif cmd == "release":
            release_all(kit)
        else:
            print("Usage: python pca9685_testbench.py [sweep <ch> | wave | all | centre | release]")
    else:
        interactive(kit)
