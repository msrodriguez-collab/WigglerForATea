"""Read and update the project's shared hardware configuration."""

import json
from pathlib import Path
from typing import Any


PROJECT_CONFIG_FILE = Path(__file__).resolve().parents[1] / "config.json"


def load_project_config(config_file=PROJECT_CONFIG_FILE) -> dict[str, Any]:
    with open(config_file, encoding="utf-8") as file:
        config = json.load(file)
    if not isinstance(config, dict):
        raise ValueError(f"Project config must contain a JSON object: {config_file}")
    return config


def save_project_config(config: dict[str, Any], config_file=PROJECT_CONFIG_FILE):
    if not isinstance(config, dict):
        raise TypeError("Project config must be a dictionary")
    with open(config_file, "w", encoding="utf-8") as file:
        json.dump(config, file, indent=4)
        file.write("\n")


def load_servo_config(config_name: str) -> dict[str, Any]:
    if not isinstance(config_name, str) or not config_name:
        raise ValueError("config_name must be a non-empty string")

    servos = load_project_config().get("servos")
    if not isinstance(servos, dict):
        raise ValueError("Project config must contain a 'servos' object")
    if config_name not in servos:
        raise KeyError(f"Servo config '{config_name}' was not found")

    servo_config = servos[config_name]
    if not isinstance(servo_config, dict):
        raise ValueError(f"Servo config '{config_name}' must be a JSON object")
    return servo_config.copy()
