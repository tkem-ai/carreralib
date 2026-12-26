import re


class ProtocolError(Exception):
    """The base class of all protocol exceptions."""


class ChecksumError(Exception):
    """Raised when a checksum is wrong."""


def chksum(buf, offset=0, size=None):
    """Compute the protocol checksum for the buffer `buf`."""
    n = len(buf)
    if offset < 0:
        raise ValueError("offset is negative")
    elif n < offset:
        raise ValueError("buffer length < offset")
    elif size is None:
        size = n - offset
    elif size < 0:
        raise ValueError("size is negative")
    elif offset + size > n:
        raise ValueError("buffer length < offset + size")
    return sum(memoryview(buf[offset : offset + size]).tolist()) & 0x0F


def pack(fmt, *args):
    """Return a bytes object containing the arguments packed according to
    the format string `fmt.`

    """
    buf = bytearray()
    argiter = iter(args)
    for match in re.finditer(_FORMAT_RE, fmt):
        count, conv = match.groups()
        if count is None:
            count = 1
        else:
            count = int(count)
        if conv in _PACK_FORMATS:
            _PACK_FORMATS[conv](buf, argiter, count)
        else:
            raise ValueError("bad character in pack format")
    # TODO: check all args used
    return bytes(buf)


def unpack(fmt, buf):
    """Unpack from the buffer `buf` according to the format string `fmt`."""
    offset = 0
    result = []
    values = memoryview(buf).tolist()
    for match in re.finditer(_FORMAT_RE, fmt):
        count, conv = match.groups()
        if count is None:
            count = 1
        else:
            count = int(count)
        if conv in _UNPACK_FORMATS:
            offset += _UNPACK_FORMATS[conv](result, buf, values, offset, count)
        else:
            raise ValueError("bad character in unpack format")
    # TODO: check all buf used
    return tuple(result)


# The encode and decode functions below build and parse the messages of
# the Control Unit by hand, which is several times faster than pack() and
# unpack().  Values are sent as nibbles, i.e. as the characters "0" to "?",
# low nibble first, followed by a checksum nibble calculated from all
# bytes but the command letter.  As "0" is 0x30, the checksum of the
# encoded bytes equals that of the plain values.


def encode_poll():
    """Return the message to poll for pending messages."""
    return b"?"


def encode_version():
    """Return the message to request the version."""
    return b"0"


def encode_reset():
    """Return the message to reset the timer."""
    return b"=101"


def encode_ignore(mask):
    """Return the message to ignore the controllers in bitmask `mask`."""
    if mask < 0 or mask > 0xFF:
        raise ValueError("Mask out of range")
    lo, hi = mask & 0xF, mask >> 4
    return bytes((0x3A, 0x30 + lo, 0x30 + hi, 0x30 + ((lo + hi) & 0xF)))


def encode_press(button_id):
    """Return the message to press the button with the given ID."""
    if button_id < 0 or button_id > 15:
        raise ValueError("Button ID out of range")
    # the checksum of a single nibble is the nibble itself
    return bytes((0x54, 0x30 + button_id, 0x30 + button_id))


def encode_setword(word, address, value, repeat=1):
    """Return the message to set command word `word` of controller
    `address` to `value`.

    """
    if word < 0 or word > 31:
        raise ValueError("Command word out of range")
    if address < 0 or address > 7:
        raise ValueError("Address out of range")
    if value < 0 or value > 15:
        raise ValueError("Value out of range")
    if repeat < 1 or repeat > 15:
        raise ValueError("Repeat count out of range")
    lo, hi = word & 0xF, word >> 4 | address << 1
    return bytes(
        (
            0x4A,
            0x30 + lo,
            0x30 + hi,
            0x30 + value,
            0x30 + repeat,
            0x30 + ((lo + hi + value + repeat) & 0xF),
        )
    )


def encode_fwu_start():
    """Return the message to start a firmware update."""
    # G: start update, B: control unit
    return b"GB2"


def encode_fwu_data(data):
    """Return the message to write a line of firmware update data."""
    return b"E" + data + bytes((0x30 + (sum(data) & 0xF),))


def encode_fwu_block(block):
    """Return the message to write a block of a line of firmware update
    data (BLE only).

    """
    return b"F" + bytes((len(block),)) + block


def encode_fwu_end():
    """Return the message to end a line of firmware update data sent in
    blocks (BLE only).

    """
    return b"E0"


def decode_status(buf):
    """Return a tuple `(fuel, start, mode, pitmask, display)` from the
    status message `buf`, where `fuel` is a tuple of eight fuel levels.

    """
    # "?:", eight fuel levels, start, mode, pit mask (two nibbles), display
    # and checksum; recent CU versions report two extra unknown bytes
    # before the checksum
    v = buf
    if v[15] & 0xF != sum(v[1:15]) & 0xF and (
        len(v) < 18 or v[17] & 0xF != sum(v[1:17]) & 0xF
    ):
        raise ChecksumError()
    return (
        (
            v[2] & 0xF,
            v[3] & 0xF,
            v[4] & 0xF,
            v[5] & 0xF,
            v[6] & 0xF,
            v[7] & 0xF,
            v[8] & 0xF,
            v[9] & 0xF,
        ),
        v[10] & 0xF,
        v[11] & 0xF,
        (v[12] & 0xF) | (v[13] & 0xF) << 4,
        v[14] & 0xF,
    )


def decode_timer(buf):
    """Return a tuple `(address, timestamp, sector)` from the timer
    message `buf`, with the one-based controller address as sent.

    """
    # "?", address, timestamp (eight nibbles), sector and checksum
    v = buf
    if v[11] & 0xF != sum(v[1:11]) & 0xF:
        raise ChecksumError()
    return (
        v[1] & 0xF,
        (v[2] & 0xF) << 24
        | (v[3] & 0xF) << 28
        | (v[4] & 0xF) << 16
        | (v[5] & 0xF) << 20
        | (v[6] & 0xF) << 8
        | (v[7] & 0xF) << 12
        | (v[8] & 0xF)
        | (v[9] & 0xF) << 4,
        v[10] & 0xF,
    )


def decode_version(buf):
    """Return the version as a string from the version message `buf`."""
    # "0", four version characters and checksum
    if buf[5] & 0xF != sum(buf[1:5]) & 0xF:
        raise ChecksumError()
    return bytes(buf[1:5]).decode()


def _pack_B(buf, args, count, base=ord("0")):
    for _ in range(count):
        arg = next(args)
        if arg < 0 or arg > 0xFF:
            raise ValueError("'B' format argument out of range")
        buf.append(base + (arg & 0xF))
        buf.append(base + (arg >> 4))


def _pack_C(buf, args, offset, base=ord("0")):
    buf.append(base + chksum(buf, offset, len(buf) - offset))


def _pack_c(buf, args, count):
    for _ in range(count):
        arg = next(args)
        if not isinstance(arg, bytes) or len(arg) != 1:
            raise ValueError("'c' format requires a bytes object of length 1")
        buf.append(arg[0])


def _pack_I(buf, args, count, base=ord("0")):
    for _ in range(count):
        arg = next(args)
        if arg < 0 or arg > 0xFFFFFFFF:
            raise ValueError("'I' format argument out of range")
        buf.append(base + ((arg >> 24) & 0xF))
        buf.append(base + ((arg >> 28) & 0xF))
        buf.append(base + ((arg >> 16) & 0xF))
        buf.append(base + ((arg >> 20) & 0xF))
        buf.append(base + ((arg >> 8) & 0xF))
        buf.append(base + ((arg >> 12) & 0xF))
        buf.append(base + ((arg >> 0) & 0xF))
        buf.append(base + ((arg >> 4) & 0xF))


def _pack_r(buf, args, count):
    for _ in range(count):
        arg = next(args)
        if arg < 0 or arg > 0xFF:
            raise ValueError("'r' format argument out of range")
        buf.append(arg)


def _pack_s(buf, args, count, base=ord("0")):
    arg = next(args)
    if not isinstance(arg, bytes):
        raise TypeError("'s' format requires a bytes object")
    buf.extend(arg.ljust(count, base.to_bytes(1, byteorder="little"))[:count])


def _pack_x(buf, args, count, base=ord("0")):
    for _ in range(count):
        buf.append(base)


def _pack_Y(buf, args, count, base=ord("0")):
    for _ in range(count):
        arg = next(args)
        if arg < 0 or arg > 0xF:
            raise ValueError("'Y' format argument out of range")
        buf.append(base + arg)


def _unpack_B(result, buf, values, offset, count):
    for i in range(count):
        b = values[offset + i * 2] & 0x0F
        b |= (values[offset + i * 2 + 1] & 0x0F) << 4
        result.append(b)
    return count * 2


def _unpack_C(result, buf, values, offset, count):
    c = chksum(buf, count, offset - count)
    if values[offset] & 0xF != c:
        raise ChecksumError()
    return 1


def _unpack_c(result, buf, values, offset, count):
    for i in range(count):
        result.append(buf[offset + i : offset + i + 1])
    return count


def _unpack_I(result, buf, values, offset, count):
    for _ in range(count):
        n = (values[offset + 0] & 0x0F) << 24
        n |= (values[offset + 1] & 0x0F) << 28
        n |= (values[offset + 2] & 0x0F) << 16
        n |= (values[offset + 3] & 0x0F) << 20
        n |= (values[offset + 4] & 0x0F) << 8
        n |= (values[offset + 5] & 0x0F) << 12
        n |= (values[offset + 6] & 0x0F) << 0
        n |= (values[offset + 7] & 0x0F) << 4
        result.append(n)
    return count * 8


def _unpack_r(result, buf, values, offset, count):
    for i in range(count):
        result.append(values[offset + i])
    return count


def _unpack_s(result, buf, values, offset, count):
    result.append(buf[offset : offset + count])
    return count


def _unpack_x(result, buf, values, offset, count):
    return count


def _unpack_Y(result, buf, values, offset, count):
    for i in range(count):
        result.append(values[offset + i] & 0xF)
    return count


_FORMAT_RE = re.compile(r"\s*([1-9]\d*|0)?(.)\s*")

_PACK_FORMATS = {
    "B": _pack_B,
    "C": _pack_C,
    "c": _pack_c,
    "I": _pack_I,
    "r": _pack_r,
    "s": _pack_s,
    "x": _pack_x,
    "Y": _pack_Y,
}

_UNPACK_FORMATS = {
    "B": _unpack_B,
    "C": _unpack_C,
    "c": _unpack_c,
    "I": _unpack_I,
    "r": _unpack_r,
    "s": _unpack_s,
    "x": _unpack_x,
    "Y": _unpack_Y,
}
