from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from interface.cashier import Cashier
from components.dwin_lcd import DwinLCD
from time import sleep
lcd = DwinLCD(port="/dev/ttyAMA0", timeout=1.0)
lcd.connect()
cashier = Cashier()

lcd.show_welcome()
cashier.speak("Hello! Welcome to the boba stand.")
lcd.show_flavor_menu()
flavor = cashier.get_flavor()
lcd.show_boba_menu()
boba_amount = cashier.boba_amount()
lcd.show_order_summary(flavor, boba_amount)
cashier.speak(f"You ordered {flavor} tea with {boba_amount} boba.")
cashier.speak("Please wait while we prepare your order.")
lcd.show_preparing(step = "Dispensing Boba...", progress=25)
sleep(1)
lcd.show_preparing(step = "Pouring Tea...", progress=50)
sleep(1)
lcd.show_preparing(step = "Stirring...", progress=75)
sleep(1)
lcd.show_preparing(step = "Moving to Pickup Area...", progress=99)
sleep(1)
lcd.show_ready()
