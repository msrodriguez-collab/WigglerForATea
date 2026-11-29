"""Probe a Creality DWIN T5UIC1 display over UART.

On a Raspberry Pi, connect the screen's RX to GPIO14/TX (physical pin 8),
screen TX to GPIO15/RX (physical pin 10), and share ground. Pi GPIO is 3.3 V
only: verify the screen's TX voltage and level-shift it if it exceeds 3.3 V.
Power the screen from a suitable 5 V source; do not connect 5 V to a GPIO pin.

Run with ``python -m components.dwin_lcd --port /dev/serial0``.
"""

import argparse
import sys


BAUDRATE = 115200
HANDSHAKE_REQUEST = bytes.fromhex("AA 00 CC 33 C3 3C")
HANDSHAKE_RESPONSE = bytes.fromhex("AA 00 4F 4B CC 33 C3 3C")


def perform_handshake(port="/dev/serial0", timeout=1.0):
    """Send the DWIN handshake and return the bytes received from the display."""
    if timeout <= 0:
        raise ValueError("timeout must be positive")

    try:
        import serial
    except ImportError as exc:
        raise RuntimeError(
            "pyserial is required; install it with `python -m pip install pyserial`"
        ) from exc

    with serial.Serial(
        port=port,
        baudrate=BAUDRATE,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=timeout,
        write_timeout=timeout,
    ) as connection:
        connection.reset_input_buffer()
        connection.write(HANDSHAKE_REQUEST)
        connection.flush()
        return connection.read(len(HANDSHAKE_RESPONSE))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Send a UART handshake to a DWIN T5UIC1 display."
    )
    parser.add_argument(
        "--port",
        default="/dev/serial0",
        help="UART device path (default: /dev/serial0)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=1.0,
        help="seconds to wait for the display reply (default: 1.0)",
    )
    args = parser.parse_args(argv)

    try:
        response = perform_handshake(args.port, args.timeout)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"UART handshake failed: {exc}", file=sys.stderr)
        return 2

    if response == HANDSHAKE_RESPONSE:
        print("DWIN display replied OK.")
        return 0

    if response:
        received = response.hex(" ").upper()
        print(f"Unexpected reply: {received}", file=sys.stderr)
    else:
        print("No reply from the display before timeout.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
