import io
import sys
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import MagicMock, patch

from components import dwin_lcd


class DwinLcdTests(unittest.TestCase):
    def test_perform_handshake_sends_expected_frame_at_115200_8n1(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.read.return_value = dwin_lcd.HANDSHAKE_RESPONSE
        serial_module = types.ModuleType("serial")
        serial_module.Serial = MagicMock(return_value=connection)
        serial_module.EIGHTBITS = 8
        serial_module.PARITY_NONE = "N"
        serial_module.STOPBITS_ONE = 1

        with patch.dict(sys.modules, {"serial": serial_module}):
            response = dwin_lcd.perform_handshake("/dev/ttyAMA0", timeout=0.5)

        self.assertEqual(response, dwin_lcd.HANDSHAKE_RESPONSE)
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
        connection.read.assert_called_once_with(len(dwin_lcd.HANDSHAKE_RESPONSE))

    def test_rejects_nonpositive_timeout(self):
        with self.assertRaisesRegex(ValueError, "timeout must be positive"):
            dwin_lcd.perform_handshake(timeout=0)

    def test_cli_reports_unexpected_reply(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch.object(dwin_lcd, "perform_handshake", return_value=b"\x00"):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                result = dwin_lcd.main([])

        self.assertEqual(result, 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("Unexpected reply: 00", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
