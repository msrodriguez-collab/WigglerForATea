import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.dwin_lcd import DwinLCD


PORT = "/dev/ttyAMA3"
DISPLAY_WIDTH = 272
DISPLAY_HEIGHT = 480


def run_tests():
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(PROJECT_ROOT / "tests"),
            "-p",
            "test_dwin_lcd.py",
        ],
        cwd=PROJECT_ROOT,
        check=False,
    )
    if result.returncode:
        raise SystemExit(result.returncode)


def main():
    run_tests()
    with DwinLCD(
        port=PORT,
        width=DISPLAY_WIDTH,
        height=DISPLAY_HEIGHT,
    ) as display:
        display.showcase()


if __name__ == "__main__":
    main()
