import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components.nau7802 import NAU7802
from components.project_config import (
    PROJECT_CONFIG_FILE,
    load_project_config,
    save_project_config,
)

scale = NAU7802()
try:
    input("1. Clear the scale at the tea station (no cup), then press Enter...")
    zero_offset = scale.tare(samples=20)

    input("2. Place an empty serving cup on the tea station scale, then press Enter...")
    empty_cup_raw = scale._average(20)

    input("3. Fill that cup with water/tea to your ideal '100% full' line, then press Enter...")
    cal_factor = scale.calibrate(100.0, samples=20)
    empty_cup_pct = (empty_cup_raw - zero_offset) / cal_factor

    config = load_project_config()
    config["scale"] = {
        "zero_offset": zero_offset,
        "calibration_factor": cal_factor,
        "empty_cup_pct": empty_cup_pct,
    }
    save_project_config(config)

    print(
        f"Saved {PROJECT_CONFIG_FILE}! Empty cup = {empty_cup_pct:.1f}%, "
        f"Full cup = {scale.read_weight(10):.1f}%"
    )
finally:
    scale.cleanup()
