import sys
import threading
import types
import unittest
from typing import ClassVar
from unittest import mock

from carreralib import connection
from carreralib.ble import NOTIFY_UUID, OUTPUT_UUID

ADDRESS = "C6:34:FA:1D:1D:5D"


class FakeBleakClient:
    """Stands in for `bleak.BleakClient`, which needs a Bluetooth adapter."""

    error = None
    instances: ClassVar[list] = []

    def __init__(self, address):
        self.address = address
        self.written = []
        self.callback = None
        self.disconnected = threading.Event()
        self.instances.append(self)

    async def __aenter__(self):
        if self.error is not None:
            raise self.error
        return self

    async def __aexit__(self, *args):
        self.disconnected.set()

    async def start_notify(self, uuid, callback):
        assert uuid == NOTIFY_UUID
        self.callback = callback

    async def write_gatt_char(self, uuid, data):
        assert uuid == OUTPUT_UUID
        self.written.append(bytes(data))


class BLEConnectionTest(unittest.TestCase):
    TIMEOUT = 10.0

    def fake_bleak(self, **attrs):
        client = type("Client", (FakeBleakClient,), dict(attrs, instances=[]))
        bleak = types.ModuleType("bleak")
        bleak.BleakClient = client  # type: ignore[attr-defined]
        patcher = mock.patch.dict(sys.modules, {"bleak": bleak})
        patcher.start()
        self.addCleanup(patcher.stop)
        return client.instances

    def open(self):
        """Open a connection in another thread, so a hang fails the test."""
        result = []

        def target():
            try:
                result.append(connection.open(ADDRESS, timeout=1.0))
            except connection.ConnectionError as e:
                result.append(e)

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        thread.join(self.TIMEOUT)
        self.assertFalse(thread.is_alive(), "connection.open() does not return")
        self.assertEqual(len(result), 1, "connection.open() failed")
        return result[0]

    def test_connect(self):
        clients = self.fake_bleak()
        conn = self.open()
        (client,) = clients
        self.assertIsInstance(conn, connection.Connection)
        try:
            self.assertEqual(client.address, ADDRESS)
            conn.send(b"?")
            # notifications ending with '$' lack the command letter
            for data, res in (
                (b"5337;$", b"05337;"),
                (b":>>>>>>0006008<$", b"?:>>>>>>0006008<"),
                (b"2003037?>1=$", b"?2003037?>1="),
            ):
                client.callback(None, bytearray(data))
                self.assertEqual(conn.recv(), res)
            # other notifications are passed on as they are
            client.callback(None, bytearray(b"J60910"))
            self.assertEqual(conn.recv(), b"J60910")
            client.callback(None, bytearray(b"2003037?>1=$"))
            with self.assertRaises(connection.BufferTooShort):
                conn.recv(11)
            with self.assertRaises(connection.TimeoutError):
                conn.recv()
            conn.send(b"J60910", 1, 2)
            with self.assertRaises(ValueError):
                conn.send(b"J60910", 7)
            self.assertEqual(conn.max_fwu_block_size, 18)
        finally:
            conn.close()
        self.assertEqual(client.written, [b"?", b"60"])
        self.assertTrue(client.disconnected.is_set())
        conn.close()

    def test_connect_error(self):
        error = OSError("Device not found")
        self.fake_bleak(error=error)
        result = self.open()
        self.assertIsInstance(result, connection.ConnectionError)
        self.assertIs(result.__cause__, error)
