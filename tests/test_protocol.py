import unittest

from carreralib import protocol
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


class MessageTest(unittest.TestCase):
    """The encode and decode functions must agree with pack() and unpack()."""

    def test_encode_constants(self):
        self.assertEqual(protocol.encode_poll(), b"?")
        self.assertEqual(protocol.encode_version(), b"0")
        self.assertEqual(protocol.encode_reset(), pack("cYYC", b"=", 1, 0))
        self.assertEqual(protocol.encode_fwu_start(), pack("ccC", b"G", b"B"))
        self.assertEqual(protocol.encode_fwu_end(), pack("cC", b"E"))

    def test_encode_ignore(self):
        self.assertEqual(protocol.encode_ignore(0xC0), b":0<<")
        for mask in range(256):
            self.assertEqual(protocol.encode_ignore(mask), pack("cBC", b":", mask))
        for mask in (-1, 256):
            with self.subTest(mask=mask), self.assertRaises(ValueError):
                protocol.encode_ignore(mask)

    def test_encode_press(self):
        self.assertEqual(protocol.encode_press(2), b"T22")
        for button_id in range(16):
            self.assertEqual(
                protocol.encode_press(button_id), pack("cYC", b"T", button_id)
            )
        for button_id in (-1, 16):
            with self.subTest(button_id=button_id), self.assertRaises(ValueError):
                protocol.encode_press(button_id)

    def test_encode_setword(self):
        self.assertEqual(protocol.encode_setword(6, 0, 9), b"J60910")
        self.assertEqual(protocol.encode_setword(31, 7, 15, 15), b"J????<")
        for word in range(32):
            for address in range(8):
                for value, repeat in ((0, 1), (5, 2), (15, 15)):
                    self.assertEqual(
                        protocol.encode_setword(word, address, value, repeat),
                        pack("cBYYC", b"J", word | address << 5, value, repeat),
                    )
        for args in (
            (-1, 0, 0, 1),
            (32, 0, 0, 1),
            (0, -1, 0, 1),
            (0, 8, 0, 1),
            (0, 0, -1, 1),
            (0, 0, 16, 1),
            (0, 0, 0, 0),
            (0, 0, 0, 16),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                protocol.encode_setword(*args)

    def test_encode_fwu(self):
        data = b":10000000ABCD"
        self.assertEqual(protocol.encode_fwu_data(data), b"E:10000000ABCD5")
        self.assertEqual(protocol.encode_fwu_data(data), pack("c13sC", b"E", data))
        self.assertEqual(protocol.encode_fwu_data(b""), b"E0")
        self.assertEqual(protocol.encode_fwu_block(b"AB"), b"F\x02AB")
        self.assertEqual(protocol.encode_fwu_block(data), pack("cr13s", b"F", 13, data))

    def test_decode_status(self):
        for buf, fmt in (
            (b"?:>>>>>>0006008<", "2x8YYYBYC"),
            (b"?:0123456795506?", "2x8YYYBYC"),
            # recent CU versions report two extra bytes
            (b"?:>>>>>>000600800<", "2x8YYYBYxxC"),
        ):
            with self.subTest(buf=buf):
                fuel, start, mode, pitmask, display = protocol.decode_status(buf)
                self.assertEqual(
                    (*fuel, start, mode, pitmask, display), unpack(fmt, buf)
                )
                self.assertEqual(
                    protocol.decode_status(bytearray(buf)),
                    (fuel, start, mode, pitmask, display),
                )
        self.assertEqual(
            protocol.decode_status(b"?:0123456795506?"),
            ((0, 1, 2, 3, 4, 5, 6, 7), 9, 5, 5, 6),
        )
        for buf in (b"?:>>>>>>0006008=", b"?:>>>>>>000600800="):
            with self.subTest(buf=buf), self.assertRaises(ChecksumError):
                protocol.decode_status(buf)

    def test_decode_timer(self):
        for buf, res in (
            (b"?2003037?>1=", (2, 226287, 1)),
            (b"?10000000124", (1, 16, 2)),
            (b"?8????????33", (8, 0xFFFFFFFF, 3)),
        ):
            with self.subTest(buf=buf):
                self.assertEqual(protocol.decode_timer(buf), res)
                self.assertEqual(protocol.decode_timer(bytearray(buf)), res)
                self.assertEqual(unpack("xYIYC", buf), res)
        with self.assertRaises(ChecksumError):
            protocol.decode_timer(b"?2003037?>1>")

    def test_decode_version(self):
        self.assertEqual(protocol.decode_version(b"053372"), "5337")
        self.assertEqual(protocol.decode_version(bytearray(b"053372")), "5337")
        with self.assertRaises(ChecksumError):
            protocol.decode_version(b"053373")
