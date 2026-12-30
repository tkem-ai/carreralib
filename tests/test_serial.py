import io
import unittest
from unittest import mock

from carreralib import connection


class FakeSerial:
    """Stands in for the port object returned by `serial.serial_for_url()`."""

    def __init__(self, data=b""):
        self.input = io.BytesIO(data)
        self.written = bytearray()
        self.flushed = self.closed = 0

    def read(self):
        # an empty result means the timeout has expired
        return self.input.read(1)

    def write(self, data):
        self.written.extend(data)

    def flush(self):
        self.flushed += 1

    def close(self):
        self.closed += 1


class SerialConnectionTest(unittest.TestCase):
    def open(self, data=b"", **kwargs):
        serial = FakeSerial(data)
        with mock.patch("carreralib.serial.serial_for_url") as serial_for_url:
            serial_for_url.return_value = serial
            conn = connection.open("/dev/ttyUSB0", **kwargs)
        self.addCleanup(conn.close)
        return conn, serial, serial_for_url

    def test_open(self):
        conn, serial, serial_for_url = self.open(timeout=1.5)
        self.assertIsInstance(conn, connection.Connection)
        serial_for_url.assert_called_once_with(
            "/dev/ttyUSB0", baudrate=19200, timeout=1.5
        )
        self.assertIsNone(conn.max_fwu_block_size)
        conn.close()
        self.assertEqual(serial.closed, 1)

    def test_open_default_timeout(self):
        _, _, serial_for_url = self.open()
        serial_for_url.assert_called_once_with(
            "/dev/ttyUSB0", baudrate=19200, timeout=None
        )

    def test_recv(self):
        # messages end with '$', or with '#' for unknown commands
        conn, _, _ = self.open(b"05321;$?:>>>>>>0006008<$#J60910$")
        self.assertEqual(conn.recv(), b"05321;")
        self.assertEqual(conn.recv(), b"?:>>>>>>0006008<")
        self.assertEqual(conn.recv(), b"")
        self.assertEqual(conn.recv(), b"J60910")

    def test_recv_timeout(self):
        for data in (b"", b"0532"):
            with self.subTest(data=data):
                conn, _, _ = self.open(data)
                with self.assertRaises(connection.TimeoutError):
                    conn.recv()

    def test_recv_maxlength(self):
        conn, _, _ = self.open(b"0123$4567$")
        self.assertEqual(conn.recv(4), b"0123")
        with self.assertRaises(connection.BufferTooShort):
            conn.recv(3)

    def test_send(self):
        for args, written in (
            ((0, None), b'"J60910$'),
            ((2, None), b'"0910$'),
            ((2, 3), b'"091$'),
            ((6, None), b'"$'),
        ):
            with self.subTest(args=args):
                conn, serial, _ = self.open()
                conn.send(b"J60910", *args)
                self.assertEqual(serial.written, written)
                self.assertEqual(serial.flushed, 1)

    def test_send_default(self):
        conn, serial, _ = self.open()
        conn.send(b"?")
        self.assertEqual(serial.written, b'"?$')

    def test_send_errors(self):
        for args in (
            (-1, None),
            (7, None),
            (0, -1),
            (0, 7),
            (4, 3),
        ):
            with self.subTest(args=args):
                conn, serial, _ = self.open()
                with self.assertRaises(ValueError):
                    conn.send(b"J60910", *args)
                self.assertEqual(serial.written, b"")

    def test_scan(self):
        port = mock.Mock(device="/dev/ttyUSB0", description="USB-Serial Controller")
        with (
            mock.patch("serial.tools.list_ports.comports", return_value=[port]),
            mock.patch("carreralib.ble.BLEConnection.scan", return_value=iter(())),
        ):
            devices = list(connection.scan())
        self.assertEqual(devices, [("/dev/ttyUSB0", "USB-Serial Controller")])
