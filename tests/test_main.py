import unittest
from unittest import mock

from carreralib import ControlUnit

from . import FakeConnection

try:
    import curses
except ImportError:  # pragma: no cover
    raise unittest.SkipTest("curses not available") from None

from carreralib.__main__ import RMS, formattime, posgetter

STATUS = b"?:>>>>>>0006008<"


class RMSTest(unittest.TestCase):
    def rms(self, *responses, keys=()):
        # RMS.reset() polls for a status, then resets timer and position tower
        self.connection = FakeConnection(STATUS, b"=101", b"J60910", *responses)
        window = mock.Mock()
        window.getmaxyx.return_value = (24, 80)
        window.getch.side_effect = [*keys, ord("q")]
        with mock.patch.object(curses, "color_pair", return_value=0):
            return RMS(ControlUnit(self.connection), window)

    def test_unknown_data(self):
        # an empty message makes poll() return None
        rms = self.rms(STATUS, b"", keys=[-1, -1])
        with self.assertLogs("carreralib.__main__", "WARNING") as logs:
            rms.run()
        self.assertEqual(len(logs.records), 1)
        self.assertIn("None", logs.records[0].getMessage())
        self.assertEqual(self.connection.responses, [])

    def test_status(self):
        pit = b"?:>>>>>>0006108="  # controller #1 in the pit lane
        rms = self.rms(pit, STATUS, pit, keys=[-1, -1, -1])
        rms.run()
        self.assertEqual(
            [driver.pits for driver in rms.drivers], [2, 0, 0, 0, 0, 0, 0, 0]
        )
        self.assertEqual([driver.fuel for driver in rms.drivers], [14] * 6 + [0, 0])
        self.assertEqual(rms.status.mode, 6)

    def test_keys(self):
        rms = self.rms(b"T", STATUS, b"T", b"", keys=[ord(" "), 27])
        rms.run()
        self.assertEqual(self.connection.sent[3:], [b"T22", b"?", b"T11", b"?"])


class DriverTest(unittest.TestCase):
    def test_newlap(self):
        driver = RMS.Driver(1)
        self.assertEqual((driver.num, driver.laps, driver.time), (1, 0, None))
        for timestamp, laps, laptime, bestlap in (
            (1000, 0, None, None),
            (6000, 1, 5000, 5000),
            (10000, 2, 4000, 4000),
            (16000, 3, 6000, 4000),
        ):
            driver.newlap(ControlUnit.Timer(0, timestamp, 1))
            self.assertEqual(driver.time, timestamp)
            self.assertEqual(driver.laps, laps)
            self.assertEqual(driver.laptime, laptime)
            self.assertEqual(driver.bestlap, bestlap)

    def test_posgetter(self):
        drivers = [RMS.Driver(num) for num in (1, 2, 3)]
        for driver, timestamps in zip(drivers, ((1000, 9000), (2000, 8000), (3000,))):
            for timestamp in timestamps:
                driver.newlap(ControlUnit.Timer(0, timestamp, 1))
        # more laps first, then the earlier time
        self.assertEqual([d.num for d in sorted(drivers, key=posgetter)], [2, 1, 3])


class FormatTimeTest(unittest.TestCase):
    def test_default(self):
        self.assertEqual(formattime(5042), "5.042")

    def test_formattime(self):
        for args, res in (
            ((None, False), "n/a"),
            ((0, False), "0.000"),
            ((5042, False), "5.042"),
            ((65042, False), "65.042"),
            ((None, True), "n/a"),
            ((0, True), "0:00.000"),
            ((65042, True), "1:05.042"),
            ((3599999, True), "59:59.999"),
            ((3600000, True), "1:00:00.000"),
            ((3725042, True), "1:02:05.042"),
        ):
            with self.subTest(args=args):
                self.assertEqual(formattime(*args), res)
