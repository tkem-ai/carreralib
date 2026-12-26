import unittest
from unittest import mock

from carreralib import ControlUnit

from . import FakeConnection

try:
    import curses
except ImportError:  # pragma: no cover
    raise unittest.SkipTest("curses not available") from None

from carreralib.__main__ import RMS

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
