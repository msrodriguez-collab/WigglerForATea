from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.a4988_stepper import A4988_Double_Stepper
from time import sleep

TURNTABLE = 5
AUGER     = 6
DIR       = 13
ENABLE    = 26

steppers = A4988_Double_Stepper(DIR, TURNTABLE, AUGER, ENABLE)
turntable = steppers.motor1()
auger     = steppers.motor2()

# Test turning the turntable and auger
try:
    turntable.turn(90, 112.5)
    sleep(1)
    auger.turn(360, 112.5)
finally:
    # Ensure motors are stopped on exit or error
    turntable.turn(0, 0)
    auger.turn(0, 0)
    steppers.cleanup()
    print("Test completed, motors stopped.")

