import unittest

from carreralib.protocol import ChecksumError, chksum, pack, unpack


class ProtocolTest(unittest.TestCase):
    def test_chksum(self):
        for buf, res in (
            (b"", 0),
            (b"0", 0),
            (b"1", 1),
            (b"5321", 0xB),
            (b"6091", 0),
        ):
            self.assertEqual(chksum(buf), res)
        for buf, offset, res in (
            (b"5321", 0, 0xB),
            (b":5321", 1, 0xB),
        ):
            self.assertEqual(chksum(buf, offset), res)
        for buf, offset, size, res in (
            (b"5321", 0, 4, 0xB),
            (b"5321:", 0, 4, 0xB),
            (b":5321", 1, 4, 0xB),
            (b":5321:", 1, 4, 0xB),
        ):
            self.assertEqual(chksum(buf, offset, size), res)

    def test_pack(self):
        for fmt, args, res in (
            ("cBYYC", [b"J", 6, 9, 1], b"J60910"),
            ("cBYYC", [b"J", 6 | (5 << 5), 4, 1], b"J6:415"),
            ("rr3r", [0, 1, 255, 255, 255], b"\0\1\xff\xff\xff"),
        ):
            self.assertEqual(pack(fmt, *args), res)

    def test_unpack(self):
        for fmt, buf, res in (
            ("c4sC", b"05321;", (b"0", b"5321")),
            ("cBYYC", b"J60910", (b"J", 6, 9, 1)),
            ("cBYYC", b"J6:415", (b"J", 6 | (5 << 5), 4, 1)),
            ("cYIYC", b"?2003037?>1=", (b"?", 2, 226287, 1)),
            ("cYIYC", b"?20030:9211<", (b"?", 2, 236050, 1)),
            ("cYIYC", b"?200301<?618", (b"?", 2, 246127, 1)),
            ("x8YC", b":01234500?", (0, 1, 2, 3, 4, 5, 0, 0)),
            ("rr3r", b"\0\1\xff\xff\xff", (0, 1, 255, 255, 255)),
        ):
            self.assertEqual(unpack(fmt, buf), res)

    def test_chksum_errors(self):
        for args in (
            (-1, None),
            (5, None),
            (0, -1),
            (0, 5),
            (2, 3),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                chksum(b"5321", *args)

    def test_pack_formats(self):
        for fmt, args, res in (
            ("B", [0xA6], b"6:"),
            ("2B", [0, 255], b"00??"),
            ("I", [226287], b"003037?>"),
            ("I", [0x12345678], b"21436587"),
            ("I", [0xFFFFFFFF], b"????????"),
            ("4s", [b"5337"], b"5337"),
            ("4s", [b"53"], b"5300"),
            ("3x", [], b"000"),
            ("cx2Y", [b"a", 1, 15], b"a01?"),
            ("c Y\tC", [b"T", 2], b"T22"),
            # the count of 'C' is the offset to calculate the checksum from
            ("ccYC", [b"a", b"b", 5], b"ab57"),
            ("ccY2C", [b"a", b"b", 5], b"ab55"),
            ("ccY0C", [b"a", b"b", 5], b"ab58"),
        ):
            with self.subTest(fmt=fmt, args=args):
                self.assertEqual(pack(fmt, *args), res)

    def test_pack_errors(self):
        for fmt, args, exc in (
            ("B", [-1], ValueError),
            ("B", [256], ValueError),
            ("I", [-1], ValueError),
            ("I", [0x100000000], ValueError),
            ("Y", [-1], ValueError),
            ("Y", [16], ValueError),
            ("r", [-1], ValueError),
            ("r", [256], ValueError),
            ("c", [b""], ValueError),
            ("c", [b"ab"], ValueError),
            ("c", ["a"], ValueError),
            ("s", ["a"], TypeError),
            ("?", [], ValueError),
            ("c2", [b"a"], ValueError),
        ):
            with self.subTest(fmt=fmt, args=args), self.assertRaises(exc):
                pack(fmt, *args)

    def test_unpack_formats(self):
        for fmt, buf, res in (
            ("2B", b"00??", (0, 255)),
            ("I", b"21436587", (0x12345678,)),
            ("I", b"????????", (0xFFFFFFFF,)),
            ("2c2s", b"abcd", (b"a", b"b", b"cd")),
            ("ccY2C", b"ab55", (b"a", b"b", 5)),
            ("ccY0C", b"ab58", (b"a", b"b", 5)),
        ):
            with self.subTest(fmt=fmt, buf=buf):
                self.assertEqual(unpack(fmt, buf), res)

    def test_unpack_errors(self):
        for fmt, buf, exc in (
            ("c4sC", b"05321:", ChecksumError),
            ("cBYYC", b"J60911", ChecksumError),
            ("ccY2C", b"ab57", ChecksumError),
            ("?", b"0", ValueError),
        ):
            with self.subTest(fmt=fmt, buf=buf), self.assertRaises(exc):
                unpack(fmt, buf)

    def test_roundtrip(self):
        for fmt, args in (
            ("cBYYC", (b"J", 255, 15, 15)),
            ("cYIYC", (b"?", 8, 0xFFFFFFFF, 3)),
            ("c3BI4Y", (b"x", 0, 0x5A, 255, 0xDEADBEEF, 0, 5, 10, 15)),
            ("r5s2r", (18, b"AB:12", 0, 255)),
        ):
            with self.subTest(fmt=fmt):
                self.assertEqual(unpack(fmt, pack(fmt, *args)), args)
