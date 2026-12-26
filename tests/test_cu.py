import unittest

from carreralib import ControlUnit
from carreralib.protocol import ChecksumError

from . import FakeConnection

NO_PIT = (False,) * 8


class ControlUnitTest(unittest.TestCase):
    def test_close(self):
        connection = FakeConnection()
        ControlUnit(connection).close()
        self.assertTrue(connection.closed)

    def test_poll_status(self):
        for res in (
            b"?:>>>>>>0006008<",
            # recent CU versions report two extra bytes
            b"?:>>>>>>000600800<",
        ):
            with self.subTest(res=res):
                connection = FakeConnection(res)
                status = ControlUnit(connection).poll()
                self.assertIsInstance(status, ControlUnit.Status)
                self.assertEqual(
                    status, ((14, 14, 14, 14, 14, 14, 0, 0), 0, 6, NO_PIT, 8)
                )
                self.assertEqual(connection.sent, [b"?"])

    def test_poll_status_fields(self):
        cu = ControlUnit(FakeConnection(b"?:0123456795506?"))
        status = cu.poll()
        assert isinstance(status, ControlUnit.Status)
        fuel, start, mode, pit, display = status
        self.assertEqual(fuel, (0, 1, 2, 3, 4, 5, 6, 7))
        self.assertEqual(start, 9)
        self.assertEqual(mode, status.FUEL_MODE | status.PIT_LANE_MODE)
        self.assertEqual(pit, (True, False, True, False, False, False, False, False))
        self.assertEqual(display, 6)
        self.assertEqual(status, ControlUnit.Status(fuel, start, mode, pit, display))

    def test_poll_timer(self):
        for res, timer in (
            (b"?2003037?>1=", ControlUnit.Timer(1, 226287, 1)),
            (b"?10000000124", ControlUnit.Timer(0, 16, 2)),
            (b"?8????????33", ControlUnit.Timer(7, 0xFFFFFFFF, 3)),
        ):
            with self.subTest(res=res):
                connection = FakeConnection(res)
                result = ControlUnit(connection).poll()
                self.assertIsInstance(result, ControlUnit.Timer)
                self.assertEqual(result, timer)
                self.assertEqual(connection.sent, [b"?"])

    def test_poll_empty(self):
        self.assertIsNone(ControlUnit(FakeConnection(b"")).poll())

    def test_poll_checksum_error(self):
        for res in (
            b"?:>>>>>>000600800=",
            b"?2003037?>1>",
        ):
            with self.subTest(res=res), self.assertRaises(ChecksumError):
                ControlUnit(FakeConnection(res)).poll()

    def test_request_skips_unexpected_messages(self):
        connection = FakeConnection(b"J60910", b"0", b"?2003037?>1=")
        with self.assertLogs("carreralib.cu", "WARNING") as logs:
            res = ControlUnit(connection).request(b"?")
        self.assertEqual(res, b"?2003037?>1=")
        self.assertEqual(len(logs.records), 2)
        self.assertEqual(connection.responses, [])

    def test_version(self):
        connection = FakeConnection(b"053372")
        self.assertEqual(ControlUnit(connection).version(), "5337")
        self.assertEqual(connection.sent, [b"0"])

    def test_version_empty(self):
        self.assertIsNone(ControlUnit(FakeConnection(b"")).version())

    def test_version_checksum_error(self):
        with self.assertRaises(ChecksumError):
            ControlUnit(FakeConnection(b"053373")).version()
