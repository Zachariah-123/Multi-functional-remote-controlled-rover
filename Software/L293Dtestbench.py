import RPi.GPIO as GPIO
import time

# ── Pin definitions ──────────────────────────────────────────────
ENA = 17   # Motor A PWM
IN1 = 27   # Motor A direction
IN2 = 22

ENB = 18   # Motor B PWM
IN3 = 23   # Motor B direction
IN4 = 24

# ── GPIO setup ───────────────────────────────────────────────────
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

for pin in [ENA, IN1, IN2, ENB, IN3, IN4]:
    GPIO.setup(pin, GPIO.OUT)
    GPIO.output(pin, GPIO.LOW)

# PWM at 1 kHz on both enable pins
pwm_a = GPIO.PWM(ENA, 1000)
pwm_b = GPIO.PWM(ENB, 1000)
pwm_a.start(0)
pwm_b.start(0)

# ── Helper functions ─────────────────────────────────────────────
def set_motor_a(speed: int, forward: bool = True):
    """speed: 0–100 (duty cycle %). forward: True = forward."""
    GPIO.output(IN1, GPIO.HIGH if forward else GPIO.LOW)
    GPIO.output(IN2, GPIO.LOW  if forward else GPIO.HIGH)
    pwm_a.ChangeDutyCycle(max(0, min(100, speed)))

def set_motor_b(speed: int, forward: bool = True):
    GPIO.output(IN3, GPIO.HIGH if forward else GPIO.LOW)
    GPIO.output(IN4, GPIO.LOW  if forward else GPIO.HIGH)
    pwm_b.ChangeDutyCycle(max(0, min(100, speed)))

def stop_all():
    pwm_a.ChangeDutyCycle(0)
    pwm_b.ChangeDutyCycle(0)
    for pin in [IN1, IN2, IN3, IN4]:
        GPIO.output(pin, GPIO.LOW)

# ── Test sequence ────────────────────────────────────────────────
try:
    print("TEST 1 — Both motors forward at 50%")
    set_motor_a(50, forward=True)
    set_motor_b(50, forward=True)
    time.sleep(2)

    print("TEST 2 — Both motors reverse at 50%")
    set_motor_a(50, forward=False)
    set_motor_b(50, forward=False)
    time.sleep(2)

    print("TEST 3 — Motor A forward, Motor B reverse (spin in place)")
    set_motor_a(60, forward=True)
    set_motor_b(60, forward=False)
    time.sleep(2)

    print("TEST 4 — Speed ramp 0→100% (both forward)")
    for speed in range(0, 101, 5):
        set_motor_a(speed, forward=True)
        set_motor_b(speed, forward=True)
        print(f"  Speed: {speed}%")
        time.sleep(0.1)

    print("TEST 5 — Stop")
    stop_all()
    time.sleep(1)

    print("All tests complete.")

except KeyboardInterrupt:
    print("\nInterrupted by user.")

finally:
    stop_all()
    pwm_a.stop()
    pwm_b.stop()
    GPIO.cleanup()
    print("GPIO cleaned up.")