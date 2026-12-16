import io
import sys
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from components import dwin_lcd


VERSIONED_HANDSHAKE_RESPONSE = bytes.fromhex(
    "AA 00 4F 4B 5F 56 31 2E 35 00 00 50 00 01 CC 33 C3 3C"
)


def serial_stub(reply=dwin_lcd.HANDSHAKE_RESPONSE):
    connection = MagicMock()
    connection.read_until.return_value = reply
    serial_module = types.ModuleType("serial")
    serial_module.Serial = MagicMock(return_value=connection)
    serial_module.EIGHTBITS = 8
    serial_module.PARITY_NONE = "N"
    serial_module.STOPBITS_ONE = 1
    return serial_module, connection


class DwinLcdTests(unittest.TestCase):
    def test_wiggler_is_hidden_from_welcome_and_flavor_menu(self):
        for width, height in ((480, 272), (272, 240), (272, 480)):
            with self.subTest(width=width, height=height):
                serial_module, connection = serial_stub()
                with patch.dict(sys.modules, {"serial": serial_module}), patch(
                    "components.dwin_lcd.time.sleep"
                ):
                    with dwin_lcd.DwinLCD(width=width, height=height) as display:
                        display.show_welcome()
                        display.show_flavor_menu()
                frames = [call.args[0] for call in connection.write.call_args_list]
                self.assertFalse(any(b"WIGGLER" in frame for frame in frames))
                for flavor in (b"MILK", b"MATCHA", b"TARO"):
                    self.assertTrue(any(flavor in frame for frame in frames))

    def test_wiggler_order_summary_remains_supported(self):
        display = dwin_lcd.DwinLCD()
        serial_module, connection = serial_stub()
        with patch.dict(sys.modules, {"serial": serial_module}), patch(
            "components.dwin_lcd.time.sleep"
        ):
            with display:
                display.show_order_summary("wiggler", "medium")
        self.assertTrue(any(b"WIGGLER" in call.args[0] for call in connection.write.call_args_list))

    def test_perform_handshake_sends_expected_frame_at_115200_8n1(self):
        serial_module, connection = serial_stub()

        with patch.dict(sys.modules, {"serial": serial_module}), patch(
            "components.dwin_lcd.time.sleep"
        ) as sleep:
            response = dwin_lcd.perform_handshake("/dev/ttyAMA0", timeout=0.5)

        self.assertEqual(response, dwin_lcd.HANDSHAKE_RESPONSE)
        sleep.assert_called_once_with(0.75)
        serial_module.Serial.assert_called_once_with(
            port="/dev/ttyAMA0",
            baudrate=115200,
            bytesize=8,
            parity="N",
            stopbits=1,
            timeout=0.5,
            write_timeout=0.5,
        )
        connection.reset_input_buffer.assert_called_once_with()
        connection.write.assert_called_once_with(dwin_lcd.HANDSHAKE_REQUEST)
        connection.flush.assert_called_once_with()
        connection.read_until.assert_called_once_with(
            dwin_lcd.FRAME_TERMINATOR, dwin_lcd.MAX_RESPONSE_SIZE
        )
        connection.close.assert_called_once_with()

    def test_perform_handshake_accepts_versioned_response(self):
        serial_module, _ = serial_stub(VERSIONED_HANDSHAKE_RESPONSE)
        with patch.dict(sys.modules, {"serial": serial_module}), patch(
            "components.dwin_lcd.time.sleep"
        ):
            response = dwin_lcd.perform_handshake("/dev/ttyAMA3")

        self.assertEqual(response, VERSIONED_HANDSHAKE_RESPONSE)

    def test_bad_handshake_closes_serial_connection(self):
        serial_module, connection = serial_stub(b"\x00")
        with patch.dict(sys.modules, {"serial": serial_module}), patch(
            "components.dwin_lcd.time.sleep"
        ):
            with self.assertRaisesRegex(ConnectionError, "Unexpected reply: 00"):
                dwin_lcd.perform_handshake("/dev/ttyAMA3")

        connection.close.assert_called_once_with()

    def test_rejects_nonpositive_timeout(self):
        with self.assertRaisesRegex(ValueError, "timeout must be a positive"):
            dwin_lcd.DwinLCD(timeout=0)

    def test_cli_reports_unexpected_reply(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch.object(dwin_lcd, "perform_handshake", return_value=b"\x00"):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = dwin_lcd.main([])

        self.assertEqual(result, 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("Unexpected reply: 00", stderr.getvalue())

    def test_cli_accepts_versioned_handshake_response(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch.object(
            dwin_lcd, "perform_handshake", return_value=VERSIONED_HANDSHAKE_RESPONSE
        ):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = dwin_lcd.main([])

        self.assertEqual(result, 0)
        self.assertEqual(stdout.getvalue(), "Creality display handshake succeeded.\n")
        self.assertEqual(stderr.getvalue(), "")

    def test_draw_test_sends_verified_panel_frames(self):
        serial_module, connection = serial_stub(VERSIONED_HANDSHAKE_RESPONSE)

        with patch.dict(sys.modules, {"serial": serial_module}), patch(
            "components.dwin_lcd.time.sleep"
        ):
            dwin_lcd.perform_draw_test("/dev/ttyAMA3", timeout=0.5)

        frames = [call.args[0] for call in connection.write.call_args_list][1:]
        self.assertEqual([frame[1] for frame in frames], [0x40, 0x52, 0x40, 0x5B, 0x98])
        rectangle = next(frame for frame in frames if frame[1] == 0x5B)
        self.assertEqual(rectangle[2:-4], bytes.fromhex("00 46 00 46 00 C8 00 C8"))
        text = next(frame for frame in frames if frame[1] == 0x98)
        self.assertIn(b"UART3 TEST", text)
        self.assertEqual(connection.flush.call_count, 1 + len(frames))

    def test_fill_circle_emits_symmetric_rounded_rows(self):
        serial_module, connection = serial_stub(VERSIONED_HANDSHAKE_RESPONSE)
        with patch.dict(sys.modules, {"serial": serial_module}), patch(
            "components.dwin_lcd.time.sleep"
        ):
            with dwin_lcd.DwinLCD("/dev/ttyAMA3") as display:
                display.fill_circle(10, 10, 9, dwin_lcd.YELLOW)

        rectangles = [
            call.args[0]
            for call in connection.write.call_args_list
            if call.args[0][1] == 0x5B
        ]
        widths = [
            int.from_bytes(frame[6:8], "big")
            - int.from_bytes(frame[2:4], "big")
            + 1
            for frame in rectangles
        ]
        self.assertEqual(widths, list(reversed(widths)))
        self.assertEqual(widths[0], 1)
        self.assertEqual(max(widths), 9)
        self.assertEqual(len(rectangles), 9)
        self.assertEqual(connection.flush.call_count, 3)

    def test_mascot_uses_larger_round_body_segments(self):
        serial_module, connection = serial_stub(VERSIONED_HANDSHAKE_RESPONSE)
        with patch.dict(sys.modules, {"serial": serial_module}), patch(
            "components.dwin_lcd.time.sleep"
        ):
            with dwin_lcd.DwinLCD("/dev/ttyAMA3") as display:
                display.draw_mascot(10, 10, scale=dwin_lcd.MASCOT_SCALE)

        rectangles = [
            call.args[0]
            for call in connection.write.call_args_list
            if call.args[0][1] == 0x5B
        ]
        dimensions = [
            (
                int.from_bytes(frame[6:8], "big")
                - int.from_bytes(frame[2:4], "big")
                + 1,
                int.from_bytes(frame[8:10], "big")
                - int.from_bytes(frame[4:6], "big")
                + 1,
            )
            for frame in rectangles
        ]
        self.assertEqual(dimensions.count((35, 4)), 15)

    def test_portrait_marker_screen_marks_expected_edges(self):
        serial_module, connection = serial_stub(VERSIONED_HANDSHAKE_RESPONSE)
        with patch.dict(sys.modules, {"serial": serial_module}), patch(
            "components.dwin_lcd.time.sleep"
        ):
            with dwin_lcd.DwinLCD(
                "/dev/ttyAMA3", width=272, height=480
            ) as display:
                display.show_marker_screen()

        frames = [call.args[0] for call in connection.write.call_args_list]
        palette_frames = [frame for frame in frames if frame[1] == 0x40]
        self.assertTrue(
            any(
                frame[4:6] == dwin_lcd.PINK.to_bytes(2, "big")
                for frame in palette_frames
            )
        )
        text_frames = [frame for frame in frames if frame[1] == 0x98]
        for label in (b"PORTRAIT CHECK", b"X000", b"X240", b"Y080", b"Y440"):
            self.assertTrue(any(label in frame for frame in text_frames), label)

        rectangles = [frame for frame in frames if frame[1] == 0x5B]
        coordinates = [
            tuple(
                int.from_bytes(frame[start : start + 2], "big")
                for start in range(2, 10, 2)
            )
            for frame in rectangles
        ]
        self.assertIn((4, 56, 267, 475), coordinates)
        self.assertIn((268, 54, 269, 475), coordinates)
        self.assertIn((2, 476, 269, 477), coordinates)

    def test_cli_draw_test_runs_after_successful_handshake(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch.object(
            dwin_lcd, "perform_handshake", return_value=VERSIONED_HANDSHAKE_RESPONSE
        ), patch.object(dwin_lcd, "perform_draw_test") as draw_test:
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = dwin_lcd.main(
                    ["--port", "/dev/ttyAMA3", "--timeout", "0.5", "--draw-test"]
                )

        self.assertEqual(result, 0)
        draw_test.assert_called_once_with("/dev/ttyAMA3", 0.5)
        self.assertEqual(stderr.getvalue(), "")

    def test_cli_runs_showcase_with_requested_geometry(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch.object(dwin_lcd, "perform_showcase") as showcase:
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = dwin_lcd.main(
                    [
                        "--port",
                        "/dev/ttyAMA3",
                        "--width",
                        "240",
                        "--height",
                        "320",
                        "--showcase",
                        "--page-delay",
                        "0",
                    ]
                )

        self.assertEqual(result, 0)
        showcase.assert_called_once_with("/dev/ttyAMA3", 1.0, 240, 320, 0.0)
        self.assertEqual(stderr.getvalue(), "")

    def test_pages_render_with_landscape_and_portrait_dimensions(self):
        for width, height in (
            (480, 272),
            (320, 240),
            (272, 480),
            (240, 320),
        ):
            with self.subTest(width=width, height=height):
                serial_module, connection = serial_stub(VERSIONED_HANDSHAKE_RESPONSE)
                with patch.dict(sys.modules, {"serial": serial_module}), patch(
                    "components.dwin_lcd.time.sleep"
                ):
                    with dwin_lcd.DwinLCD(
                        "/dev/ttyAMA3", width=width, height=height
                    ) as display:
                        with self.assertRaises(ValueError):
                            display.show_main_menu(selected_index=3)
                        with self.assertRaises(ValueError):
                            display.fill_rect(
                                width - 1, height - 1, 2, 2, dwin_lcd.WHITE
                            )

                        display.show_welcome()
                        display.show_main_menu(selected_index=1)
                        display.show_flavor_menu(selected_index=2)
                        display.show_boba_menu(selected_index=3)
                        display.show_order_summary("taro", "large")
                        display.show_preparing(
                            "STIRRING", "Mixing the tea", progress=75, spicy=True
                        )
                        display.show_ready()
                        display.show_station_status()
                        display.show_about()
                        display.showcase(page_delay=0)

                frames = [call.args[0] for call in connection.write.call_args_list]
                commands = [frame[1] for frame in frames if frame.startswith(b"\xAA")]
                self.assertIn(0x40, commands)
                self.assertIn(0x52, commands)
                self.assertIn(0x5B, commands)
                self.assertIn(0x98, commands)
                self.assertTrue(any(b"--" in frame for frame in frames))
                welcome_text = next(
                    frame for frame in frames if b"SAY A FLAVOR" in frame
                )
                expected_text_x = (
                    width // 2 if width >= 400 and width >= height else 12
                )
                self.assertEqual(
                    int.from_bytes(welcome_text[2:4], "big"), expected_text_x
                )
                connection.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
