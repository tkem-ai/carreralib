import unittest
from unittest import mock

from carreralib import connection


class ConnectionTest(unittest.TestCase):
    def open(self, device, **kwargs):
        with (
            mock.patch("carreralib.ble.BLEConnection") as ble,
            mock.patch("carreralib.serial.SerialConnection") as serial,
        ):
            ble.return_value = "ble"
            serial.return_value = "serial"
            result = connection.open(device, **kwargs)
        backend = ble if result == "ble" else serial
        backend.assert_called_once_with(device, **kwargs)
        return result

    def test_open_ble(self):
        for device in (
            "C6:34:FA:1D:1D:5D",
            "c6:34:fa:1d:1d:5d",
            # macOS reports UUIDs instead of MAC addresses
            "0E6A1C3F-7B52-4D8E-9A10-3C5D7E9F1B24",
            "0e6a1c3f-7b52-4d8e-9a10-3c5d7e9f1b24",
        ):
            with self.subTest(device=device):
                self.assertEqual(self.open(device, timeout=1.0), "ble")

    def test_open_serial(self):
        for device in (
            "/dev/ttyUSB0",
            "/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_A50285BI-if00-port0",
            "/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0",
            "/dev/cu.usbserial-A-B-C-D",
            "COM3",
            "loop://",
            "socket://localhost:7000",
            "rfc2217://192.168.0.1:2217",
            "hwgrep://0403:6001",
            "a-b-c-d-e",
            "1:2:3:4:5:6",
            "C6:34:FA:1D:1D:5D:00",
            "0E6A1C3F-7B52-4D8E-9A10-3C5D7E9F1B24-00",
        ):
            with self.subTest(device=device):
                self.assertEqual(self.open(device, timeout=1.0), "serial")

    def test_base_class(self):
        conn = connection.Connection("device", timeout=1.0)
        self.assertIsNone(conn.max_fwu_block_size)
        with self.assertRaises(NotImplementedError):
            conn.recv()
        with self.assertRaises(NotImplementedError):
            conn.send(b"?")
        conn.close()

    def test_exceptions(self):
        self.assertTrue(
            issubclass(connection.BufferTooShort, connection.ConnectionError)
        )
        self.assertTrue(issubclass(connection.TimeoutError, connection.ConnectionError))
