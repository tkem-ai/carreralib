import unittest

from carreralib import ControlUnit
from carreralib.protocol import ChecksumError

from . import FakeConnection

NO_PIT = (False,) * 8

REPLIES = {
    "press": b"T",
    "start": b"T",
    "reset": b"=",
    "ignore": b":",
    "fwu_start": b"G",
    "fwu_write": b"E",
}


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
            b"?:>>>>>>0006008=",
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


class ControlUnitCommandTest(unittest.TestCase):
    def sent(self, method, *args, responses=1):
        # each message sent is answered with its command letter
        connection = FakeConnection()
        cu = ControlUnit(connection)
        connection.responses = [REPLIES.get(method, b"J")] * responses
        getattr(cu, method)(*args)
        self.assertEqual(connection.responses, [])
        return connection.sent

    def test_setword(self):
        for args, buf in (
            ((0, 0, 0), b"J00011"),
            ((6, 0, 9), b"J60910"),
            ((31, 7, 15, 15), b"J????<"),
        ):
            with self.subTest(args=args):
                self.assertEqual(self.sent("setword", *args), [buf])

    def test_setword_range(self):
        for args in (
            (-1, 0, 0),
            (32, 0, 0),
            (0, -1, 0),
            (0, 8, 0),
            (0, 0, -1),
            (0, 0, 16),
            (0, 0, 0, 0),
            (0, 0, 0, 16),
        ):
            with self.subTest(args=args):
                connection = FakeConnection()
                with self.assertRaises(ValueError):
                    ControlUnit(connection).setword(*args)
                self.assertEqual(connection.sent, [])

    def test_setspeed(self):
        self.assertEqual(self.sent("setspeed", 0, 10), [b"J00:2<"])

    def test_setbrake(self):
        self.assertEqual(self.sent("setbrake", 1, 5), [b"J1252:"])

    def test_setfuel(self):
        self.assertEqual(self.sent("setfuel", 2, 15), [b"J24?27"])

    def test_setlap(self):
        self.assertEqual(
            self.sent("setlap", 171, responses=2),
            [b"J1?:1;", b"J2?;1="],
        )

    def test_setlap_range(self):
        for value in (-1, 256):
            with self.subTest(value=value):
                connection = FakeConnection()
                with self.assertRaises(ValueError):
                    ControlUnit(connection).setlap(value)
                self.assertEqual(connection.sent, [])

    def test_setpos(self):
        self.assertEqual(self.sent("setpos", 3, 8), [b"J66815"])

    def test_setpos_range(self):
        for position in (0, 9):
            with self.subTest(position=position):
                connection = FakeConnection()
                with self.assertRaises(ValueError):
                    ControlUnit(connection).setpos(0, position)
                self.assertEqual(connection.sent, [])

    def test_clrpos(self):
        self.assertEqual(self.sent("clrpos"), [b"J60910"])

    def test_press(self):
        for button_id, buf in (
            (ControlUnit.PACE_CAR_ESC_BUTTON_ID, b"T11"),
            (ControlUnit.START_ENTER_BUTTON_ID, b"T22"),
            (ControlUnit.SPEED_BUTTON_ID, b"T55"),
            (ControlUnit.BRAKE_BUTTON_ID, b"T66"),
            (ControlUnit.FUEL_BUTTON_ID, b"T77"),
            (ControlUnit.CODE_BUTTON_ID, b"T88"),
        ):
            with self.subTest(button_id=button_id):
                self.assertEqual(self.sent("press", button_id), [buf])

    def test_press_range(self):
        for button_id in (-1, 16):
            with self.subTest(button_id=button_id):
                connection = FakeConnection()
                with self.assertRaises(ValueError):
                    ControlUnit(connection).press(button_id)
                self.assertEqual(connection.sent, [])

    def test_start(self):
        self.assertEqual(self.sent("start"), [b"T22"])

    def test_reset(self):
        self.assertEqual(self.sent("reset"), [b"=101"])

    def test_ignore(self):
        self.assertEqual(self.sent("ignore", 0xC0), [b":0<<"])

    def test_ignore_range(self):
        for mask in (-1, 256):
            with self.subTest(mask=mask):
                connection = FakeConnection()
                with self.assertRaises(ValueError):
                    ControlUnit(connection).ignore(mask)
                self.assertEqual(connection.sent, [])

    def test_fwu_start(self):
        self.assertEqual(self.sent("fwu_start"), [b"GB2"])

    def test_fwu_write(self):
        self.assertEqual(
            self.sent("fwu_write", b":10000000ABCD"),
            [b"E:10000000ABCD5"],
        )

    def test_fwu_write_blocks(self):
        # with a maximum block size, as for BLE, data is sent in blocks
        connection = FakeConnection(b"F", b"F", b"F", b"E")
        connection.max_fwu_block_size = 18
        ControlUnit(connection).fwu_write(b":" + b"A" * 40)
        self.assertEqual(
            connection.sent,
            [
                b"F\x12:" + b"A" * 17,
                b"F\x12" + b"A" * 18,
                b"F\x05" + b"A" * 5,
                b"E0",
            ],
        )
        self.assertEqual(connection.responses, [])
