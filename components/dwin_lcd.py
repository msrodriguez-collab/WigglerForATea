"""UART helpers and page renderers for the tea-station display.

Run ``python -m components.dwin_lcd --showcase`` to cycle the built-in pages.
The default canvas is a 272x480 portrait layout; pass ``--width``
and ``--height`` for panels with a different resolution. Menu highlights are
static output; an application must provide input to change the selection.

Example:

    with DwinLCD("/dev/ttyAMA3") as lcd:
        lcd.show_order_summary("matcha", "medium")
        lcd.show_preparing("STIRRING", progress=60)
        lcd.show_ready()

Raspberry Pi GPIO is 3.3 V only. Verify the display TX voltage and level-shift
it if it exceeds 3.3 V; power the display from a suitable 5 V source, never a
GPIO pin.
"""

import argparse
import math
import sys
import time


HANDSHAKE_REQUEST = bytes.fromhex("AA 00 CC 33 C3 3C")
HANDSHAKE_RESPONSE = bytes.fromhex("AA 00 4F 4B CC 33 C3 3C")
FRAME_TERMINATOR = bytes.fromhex("CC 33 C3 3C")
MAX_RESPONSE_SIZE = 128

DEFAULT_WIDTH = 272
DEFAULT_HEIGHT = 480
MASCOT_SCALE = 2
MASCOT_WIDTH = 82 * MASCOT_SCALE

BLACK = 0x0000
WHITE = 0xFFFF
NAVY = 0x0841
PANEL = 0x2104
YELLOW = 0xFFE0
ORANGE = 0xFD20
PURPLE = 0x801F
PINK = 0xF81F
GREEN = 0x07E0
TEAL = 0x05B5
GRAY = 0xAD55

_HANDSHAKE_PREFIX = b"\xAA\x00OK_V"


def _uint16(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if not 0 <= value <= 0xFFFF:
        raise ValueError(f"{name} must be between 0 and 65535")
    return value.to_bytes(2, "big")


def _frame(command, payload=b""):
    return b"\xAA" + bytes((command,)) + payload + FRAME_TERMINATOR


def _is_handshake_response(response):
    return (
        response == HANDSHAKE_RESPONSE
        or (
            response.startswith(_HANDSHAKE_PREFIX)
            and response.endswith(FRAME_TERMINATOR)
        )
    )


class DwinLCD:
    """Drawing API for verified UART display commands and tea-station pages."""

    def __init__(
        self,
        port="/dev/serial0",
        timeout=1.0,
        width=DEFAULT_WIDTH,
        height=DEFAULT_HEIGHT,
    ):
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be a positive finite number")
        for value, name in ((width, "width"), (height, "height")):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")

        self.port = port
        self.timeout = timeout
        self.width = width
        self.height = height
        self._connection = None
        self.handshake_response = None
        self._foreground = WHITE
        self._background = NAVY
        self._palette = None

    def connect(self):
        if self._connection is not None:
            raise RuntimeError("display is already connected")

        try:
            import serial
        except ImportError as exc:
            raise RuntimeError(
                "pyserial is required; install it with `python -m pip install pyserial`"
            ) from exc

        connection = serial.Serial(
            port=self.port,
            baudrate=115200,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=self.timeout,
            write_timeout=self.timeout,
        )
        accepted = False
        try:
            connection.reset_input_buffer()
            connection.write(HANDSHAKE_REQUEST)
            connection.flush()
            time.sleep(0.75)
            response = connection.read_until(FRAME_TERMINATOR, MAX_RESPONSE_SIZE)
            if not _is_handshake_response(response):
                raise ConnectionError(
                    f"Unexpected reply: {response.hex(' ').upper() or 'no data'}"
                )
            self._connection = connection
            self.handshake_response = response
            self._palette = None
            accepted = True
            return response
        finally:
            if not accepted:
                connection.close()

    def close(self):
        connection = self._connection
        self._connection = None
        if connection is not None:
            connection.close()

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, _exc_type, _exc_value, _traceback):
        del _exc_type, _exc_value, _traceback
        self.close()
        return False

    def _send(self, command, payload=b"", flush=True):
        if self._connection is None:
            raise RuntimeError("connect to the display before drawing")
        self._connection.write(_frame(command, payload))
        if flush:
            self._connection.flush()

    def flush(self):
        if self._connection is None:
            raise RuntimeError("connect to the display before flushing")
        self._connection.flush()

    def set_palette(self, foreground, background):
        foreground_bytes = _uint16(foreground, "foreground")
        background_bytes = _uint16(background, "background")
        if self._connection is None:
            raise RuntimeError("connect to the display before changing its palette")
        palette = (foreground, background)
        if self._palette == palette:
            return
        self._send(0x40, foreground_bytes + background_bytes)
        self._palette = palette
        self._foreground = foreground
        self._background = background

    def clear(self, background=NAVY):
        self.set_palette(self._foreground, background)
        self._send(0x52)

    def _send_rect(self, x, y, width, height, flush=True):
        payload = (
            _uint16(x, "x")
            + _uint16(y, "y")
            + _uint16(x + width - 1, "right")
            + _uint16(y + height - 1, "bottom")
        )
        self._send(0x5B, payload, flush=flush)

    def fill_rect(self, x, y, width, height, color):
        for value, name in ((x, "x"), (y, "y"), (width, "width"), (height, "height")):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
        if x < 0 or y < 0 or width <= 0 or height <= 0:
            raise ValueError("coordinates must be non-negative and dimensions positive")
        if x + width > self.width or y + height > self.height:
            raise ValueError("rectangle must fit within the configured display")

        self.set_palette(color, self._background)
        self._send_rect(x, y, width, height)

    def fill_circle(self, x, y, diameter, color):
        for value, name in ((x, "x"), (y, "y"), (diameter, "diameter")):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer")
        if diameter <= 0 or x < 0 or y < 0:
            raise ValueError("diameter must be positive and coordinates non-negative")
        if x + diameter > self.width or y + diameter > self.height:
            raise ValueError("circle must fit within the configured display")

        self.set_palette(color, self._background)
        radius = (diameter - 1) / 2
        center = (diameter - 1) // 2
        bands = min(diameter, 9)
        for index in range(bands):
            top = index * diameter // bands
            bottom = (index + 1) * diameter // bands
            row_center = (top + bottom - 1) / 2
            distance = row_center - radius
            half_width = int(math.sqrt(max(0, radius**2 - distance**2)))
            self._send_rect(
                x + center - half_width,
                y + top,
                2 * half_width + 1,
                bottom - top,
                flush=False,
            )
        self.flush()

    def draw_text(
        self,
        x,
        y,
        text,
        foreground=WHITE,
        background=NAVY,
        font_size=1,
        opaque=True,
    ):
        _uint16(x, "x")
        _uint16(y, "y")
        if x >= self.width or y >= self.height:
            raise ValueError("text origin must be within the configured display")
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        encoded = text.encode("ascii")
        if not isinstance(opaque, bool):
            raise TypeError("opaque must be a boolean")
        if isinstance(font_size, bool) or not isinstance(font_size, int):
            raise TypeError("font_size must be an integer")
        if not 0 <= font_size <= 15:
            raise ValueError("font_size must be between 0 and 15")

        mode = 0x42 if opaque else 0x02
        payload = (
            _uint16(x, "x")
            + _uint16(y, "y")
            + bytes((0, mode, font_size))
            + _uint16(foreground, "foreground")
            + _uint16(background, "background")
            + encoded
        )
        self._send(0x98, payload)

    def draw_mascot(self, x, y, scale=1, mood="sunny"):
        """Draw an original tea-bug with round segments and a purple spicy mood."""
        if isinstance(scale, bool) or not isinstance(scale, int) or scale <= 0:
            raise ValueError("scale must be a positive integer")
        if mood not in ("sunny", "spicy"):
            raise ValueError("mood must be 'sunny' or 'spicy'")

        segment = 18 * scale
        step = 16 * scale
        body = PURPLE if mood == "spicy" else YELLOW
        accent = PINK if mood == "spicy" else ORANGE
        for index in range(5):
            segment_x = x + index * step
            segment_y = y + (2 * scale if index % 2 else 0)
            self.fill_circle(segment_x, segment_y, segment, body)
            if index in (1, 3):
                self.fill_circle(
                    segment_x + 6 * scale,
                    segment_y + 6 * scale,
                    5 * scale,
                    accent,
                )

        head_x = x + 4 * step
        head_y = y
        self.fill_circle(head_x + 3 * scale, head_y + 5 * scale, 4 * scale, WHITE)
        self.fill_circle(head_x + 10 * scale, head_y + 5 * scale, 4 * scale, WHITE)
        self.fill_circle(head_x + 4 * scale, head_y + 6 * scale, 2 * scale, BLACK)
        self.fill_circle(head_x + 11 * scale, head_y + 6 * scale, 2 * scale, BLACK)
        self.fill_rect(
            head_x + 8 * scale, head_y + 12 * scale, 5 * scale, 2 * scale, accent
        )
        self.fill_circle(
            x + step + 6 * scale,
            y + segment - 2 * scale,
            5 * scale,
            accent,
        )
        self.fill_circle(
            x + 3 * step + 6 * scale,
            y + segment,
            5 * scale,
            accent,
        )

    def _header(self, title):
        self.fill_rect(0, 0, self.width, 46, PANEL)
        font_size = 2 if self.width >= 400 else 1
        self.draw_text(12, 12, title, YELLOW, PANEL, font_size=font_size)

    def show_welcome(self):
        self.clear()
        self._header("BOBA BUG TEA")
        if self.width >= 400 and self.width >= self.height:
            self.draw_mascot(22, 104, scale=MASCOT_SCALE)
            text_x = self.width // 2
            self.draw_text(text_x, 82, "SAY A FLAVOR", TEAL, NAVY)
            self.draw_text(text_x, 108, "MILK / MATCHA", WHITE)
            self.draw_text(text_x, 134, "OR TARO", WHITE)
            self.draw_text(text_x, 162, "BOBA OPTIONS", GRAY)
            self.draw_text(text_x, 188, "NONE TO LARGE", GRAY)
        elif self.width >= self.height:
            self.draw_mascot(
                max(12, (self.width - MASCOT_WIDTH) // 2),
                50,
                scale=MASCOT_SCALE,
            )
            self.draw_text(12, 104, "SAY A FLAVOR", TEAL)
            self.draw_text(12, 130, "MILK / MATCHA", WHITE)
            self.draw_text(12, 156, "OR TARO", WHITE)
            self.draw_text(12, 182, "BOBA OPTIONS", GRAY)
            self.draw_text(12, 208, "NONE TO LARGE", GRAY)
        else:
            self.draw_mascot(
                max(12, (self.width - MASCOT_WIDTH) // 2),
                66,
                scale=MASCOT_SCALE,
            )
            self.draw_text(12, 142, "SAY A FLAVOR", TEAL)
            self.draw_text(12, 170, "MILK / MATCHA", WHITE)
            self.draw_text(12, 198, "OR TARO", WHITE)
            self.draw_text(12, 226, "BOBA: NONE TO LARGE", GRAY)
            self.draw_text(12, self.height - 28, "VOICE ORDERING", YELLOW)

    def show_menu(self, title, items, selected_index=0):
        if isinstance(items, str):
            raise TypeError("items must be a sequence of strings, not a string")
        items = tuple(items)
        if not items:
            raise ValueError("menu must contain at least one item")
        if isinstance(selected_index, bool) or not isinstance(selected_index, int):
            raise TypeError("selected_index must be an integer")
        if not 0 <= selected_index < len(items):
            raise ValueError("selected_index must identify a menu item")

        self.clear()
        self._header(title)
        margin = 12
        top = 56
        row_height = min(46, (self.height - top - 8) // len(items))
        if row_height < 30:
            raise ValueError("menu has too many items for the configured display")
        for index, item in enumerate(items):
            if not isinstance(item, str):
                raise TypeError("menu items must be strings")
            item.encode("ascii")
            row_y = top + index * row_height
            selected = index == selected_index
            row_color = YELLOW if selected else PANEL
            text_color = NAVY if selected else WHITE
            self.fill_rect(
                margin, row_y, self.width - 2 * margin, row_height - 6, row_color
            )
            self.draw_text(
                margin + 8,
                row_y + 10,
                ("> " if selected else "  ") + item,
                text_color,
                row_color,
            )

    def show_main_menu(self, selected_index=0):
        self.show_menu(
            "TEA STATION", ("NEW ORDER", "STATION STATUS", "ABOUT"), selected_index
        )

    def show_flavor_menu(self, selected_index=0):
        self.show_menu("PICK A FLAVOR", ("MILK TEA", "MATCHA", "TARO"), selected_index)

    def show_boba_menu(self, selected_index=0):
        self.show_menu(
            "BOBA SIZE", ("NO BOBA", "SMALL", "MEDIUM", "LARGE"), selected_index
        )

    def show_order_summary(self, flavor, boba_size):
        flavors = {
            "milk": ("MILK TEA", WHITE),
            "matcha": ("MATCHA", GREEN),
            "taro": ("TARO", PURPLE),
            "wiggler": ("WIGGLER", YELLOW),
        }
        sizes = {
            "none": "NO BOBA",
            "small": "SMALL",
            "medium": "MEDIUM",
            "large": "LARGE",
        }
        try:
            flavor_label, flavor_color = flavors[flavor.lower()]
            size_label = sizes[boba_size.lower()]
        except (AttributeError, KeyError):
            raise ValueError("flavor or boba_size is not supported") from None

        self.clear()
        self._header("ORDER SLIP")
        if self.width >= 400 and self.width >= self.height:
            self.draw_mascot(20, 104, scale=MASCOT_SCALE)
            text_x, top = self.width // 2, 96
        elif self.width >= self.height:
            self.draw_mascot(
                max(12, (self.width - MASCOT_WIDTH) // 2),
                50,
                scale=MASCOT_SCALE,
            )
            text_x, top = 12, 100
        else:
            self.draw_mascot(
                max(12, (self.width - MASCOT_WIDTH) // 2),
                60,
                scale=MASCOT_SCALE,
            )
            text_x, top = 12, 144
        self.draw_text(text_x, top, "FLAVOR", GRAY)
        self.draw_text(text_x, top + 24, flavor_label, flavor_color, font_size=2)
        self.draw_text(text_x, top + 62, "BOBA", GRAY)
        self.draw_text(text_x, top + 86, size_label, WHITE, font_size=2)
        footer_y = self.height - 28
        self.draw_text(12, footer_y, "MADE FOR YOU", YELLOW)

    def show_preparing(self, step, detail="", progress=None, spicy=False):
        if not isinstance(step, str) or not isinstance(detail, str):
            raise TypeError("step and detail must be strings")
        if progress is not None:
            if isinstance(progress, bool) or not isinstance(progress, (int, float)):
                raise TypeError("progress must be a number or None")
            if not math.isfinite(progress) or not 0 <= progress <= 100:
                raise ValueError("progress must be between 0 and 100")

        self.clear()
        self._header("IN THE TEA KITCHEN")
        if self.width >= 400 and self.width >= self.height:
            self.draw_mascot(
                20,
                104,
                scale=MASCOT_SCALE,
                mood="spicy" if spicy else "sunny",
            )
            text_x, top = self.width // 2, 96
        elif self.width >= self.height:
            self.draw_mascot(
                max(12, (self.width - MASCOT_WIDTH) // 2),
                50,
                scale=MASCOT_SCALE,
                mood="spicy" if spicy else "sunny",
            )
            text_x, top = 12, 100
        else:
            self.draw_mascot(
                max(12, (self.width - MASCOT_WIDTH) // 2),
                60,
                scale=MASCOT_SCALE,
                mood="spicy" if spicy else "sunny",
            )
            text_x, top = 12, 144
        self.draw_text(
            text_x, top, step.upper(), PURPLE if spicy else YELLOW, font_size=2
        )
        if detail:
            self.draw_text(text_x, top + 38, detail, WHITE)
        if progress is not None:
            bar_x, bar_y, bar_width = 12, self.height - 42, self.width - 24
            self.fill_rect(bar_x, bar_y, bar_width, 14, PANEL)
            filled = round(bar_width * progress / 100)
            if filled:
                self.fill_rect(bar_x, bar_y, filled, 14, PURPLE if spicy else YELLOW)

    def show_ready(self):
        self.clear()
        self._header("ORDER READY")
        if self.width >= 400 and self.width >= self.height:
            self.draw_mascot(22, 104, scale=MASCOT_SCALE)
            self.draw_text(
                self.width // 2, 110, "TEA IS READY!", YELLOW
            )
            self.draw_text(self.width // 2, 142, "THANK YOU!", WHITE)
        elif self.width >= self.height:
            self.draw_mascot(
                max(12, (self.width - MASCOT_WIDTH) // 2),
                50,
                scale=MASCOT_SCALE,
            )
            self.draw_text(12, 104, "ENJOY YOUR TEA!", YELLOW)
            self.draw_text(12, 132, "THANK YOU!", WHITE)
        else:
            self.draw_mascot(
                max(12, (self.width - MASCOT_WIDTH) // 2),
                76,
                scale=MASCOT_SCALE,
            )
            self.draw_text(12, 154, "ENJOY YOUR TEA!", YELLOW)
            self.draw_text(12, 182, "THANK YOU!", WHITE)

    def show_station_status(self, temperature=None, weight=None, proximity=None):
        self.clear()
        self._header("STATION STATUS")
        statuses = (
            ("TEA TEMP", "--" if temperature is None else str(temperature)),
            ("CUP WEIGHT", "--" if weight is None else str(weight)),
            ("CUSTOMER", "--" if proximity is None else str(proximity)),
        )
        row_height = 42
        for index, (label, value) in enumerate(statuses):
            row_y = 68 + index * row_height
            self.draw_text(20, row_y, label, TEAL)
            self.draw_text(self.width // 2, row_y, value, WHITE)

    def show_about(self):
        self.clear()
        self._header("ABOUT THE STATION")
        self.draw_mascot(
            max(12, (self.width - MASCOT_WIDTH) // 2),
            76,
            scale=MASCOT_SCALE,
        )
        self.draw_text(12, self.height - 88, "FRESH TEA, HAPPY", YELLOW)
        self.draw_text(12, self.height - 56, "SAY A FLAVOR", WHITE)

    def show_marker_screen(self):
        self.clear(PINK)
        self.fill_rect(4, 56, self.width - 8, self.height - 60, BLACK)
        self.draw_text(8, 8, "PORTRAIT CHECK", YELLOW, BLACK)
        self.fill_rect(2, 54, self.width - 4, 2, ORANGE)
        self.fill_rect(2, self.height - 4, self.width - 4, 2, ORANGE)
        self.fill_rect(2, 54, 2, self.height - 58, ORANGE)
        self.fill_rect(self.width - 4, 54, 2, self.height - 58, ORANGE)

        for x in range(0, self.width, 60):
            self.fill_rect(x, 54, 2, 14, YELLOW)
            label_x = min(max(2, x - 6), self.width - 52)
            self.draw_text(label_x, 32, f"X{x:03}", WHITE, BLACK)

        for y in range(80, self.height - 20, 40):
            self.fill_rect(2, y, 14, 2, TEAL)
            self.draw_text(22, y - 6, f"Y{y:03}", WHITE, BLACK)

    def show_draw_test(self):
        self.clear(BLACK)
        self.fill_rect(70, 70, 131, 131, GREEN)
        self.draw_text(20, 20, "UART3 TEST", WHITE, BLACK)

    def showcase(self, page_delay=1.0):
        if isinstance(page_delay, bool) or not isinstance(page_delay, (int, float)):
            raise TypeError("page_delay must be a number")
        if not math.isfinite(page_delay) or page_delay < 0:
            raise ValueError("page_delay must be a non-negative finite number")

        pages = (
            self.show_welcome,
            self.show_main_menu,
            lambda: self.show_flavor_menu(2),
            lambda: self.show_boba_menu(3),
            lambda: self.show_order_summary("taro", "large"),
            lambda: self.show_preparing("STIRRING", "Mixing the tea", 75, spicy=True),
            self.show_ready,
            self.show_station_status,
            self.show_about,
        )
        for page in pages:
            page()
            if page_delay:
                time.sleep(page_delay)
        self.show_welcome()


def perform_handshake(port="/dev/serial0", timeout=1.0):
    with DwinLCD(port=port, timeout=timeout) as display:
        return display.handshake_response


def perform_draw_test(
    port="/dev/serial0",
    timeout=1.0,
    width=DEFAULT_WIDTH,
    height=DEFAULT_HEIGHT,
):
    with DwinLCD(port=port, timeout=timeout, width=width, height=height) as display:
        display.show_draw_test()


def perform_showcase(
    port="/dev/serial0",
    timeout=1.0,
    width=DEFAULT_WIDTH,
    height=DEFAULT_HEIGHT,
    page_delay=1.0,
):
    with DwinLCD(port=port, timeout=timeout, width=width, height=height) as display:
        display.showcase(page_delay)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Handshake with and draw on a DWIN LCD"
    )
    parser.add_argument("--port", default="/dev/serial0")
    parser.add_argument("--timeout", type=float, default=1.0)
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH)
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--draw-test", action="store_true")
    actions.add_argument("--showcase", action="store_true")
    parser.add_argument("--page-delay", type=float, default=1.0)
    args = parser.parse_args(argv)

    try:
        if args.showcase:
            try:
                perform_showcase(
                    args.port, args.timeout, args.width, args.height, args.page_delay
                )
            except (ImportError, OSError, RuntimeError, ValueError) as exc:
                print(f"Display showcase failed: {exc}", file=sys.stderr)
                return 2
            print("Displayed the tea-station page showcase.")
            return 0

        response = perform_handshake(args.port, args.timeout)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        print(f"UART handshake failed: {exc}", file=sys.stderr)
        return 2

    if not _is_handshake_response(response):
        received = response.hex(" ").upper() if response else "no data"
        print(f"Unexpected reply: {received}", file=sys.stderr)
        return 1

    print("Creality display handshake succeeded.")
    if args.draw_test:
        try:
            if (args.width, args.height) == (DEFAULT_WIDTH, DEFAULT_HEIGHT):
                perform_draw_test(args.port, args.timeout)
            else:
                perform_draw_test(args.port, args.timeout, args.width, args.height)
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            print(f"Display drawing failed: {exc}", file=sys.stderr)
            return 2
        print("Displayed the draw test.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
