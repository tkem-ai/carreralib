import logging
from collections import namedtuple

from . import connection, protocol

logger = logging.getLogger(__name__)

# Messages are built and parsed by hand here, without protocol.pack() and
# protocol.unpack(): values are sent as nibbles, i.e. as the characters
# "0" to "?", low nibble first, followed by a checksum nibble calculated
# from all bytes but the command letter.  As "0" is 0x30, the checksum of
# the encoded bytes equals that of the plain values.

# pit lane flags for all values of the 8-bit pit mask
_PIT = tuple(tuple(mask & (1 << n) != 0 for n in range(8)) for mask in range(256))


class ControlUnit:
    """Interface to a Carrera Digital 124/132 Control Unit."""

    class Status(namedtuple("Status", "fuel start mode pit display")):
        """Response type returned if no timer events are pending.

        This is a :class:`collections.namedtuple` subclass with the
        following read-only attributes:

        +-----------------+-------+-------------------------------------------+
        | Attribute       | Index | Value                                     |
        +=================+=======+===========================================+
        | :attr:`fuel`    | 0     | Eight-item list of fuel levels (0..15)    |
        +-----------------+-------+-------------------------------------------+
        | :attr:`start`   | 1     | Start light indicator (0..9)              |
        +-----------------+-------+-------------------------------------------+
        | :attr:`mode`    | 2     | 4-bit mode bit mask                       |
        +-----------------+-------+-------------------------------------------+
        | :attr:`pit`     | 3     | 8-bit pit lane bit mask                   |
        +-----------------+-------+-------------------------------------------+
        | :attr:`display` | 4     | Number of drivers to display (6 or 8)     |
        +-----------------+-------+-------------------------------------------+

        """

        __slots__ = ()

        FUEL_MODE = 0x1
        """Mode bit mask indicating fule mode is enabled."""

        REAL_MODE = 0x2
        """Mode bit mask indicating real fuel mode is enabled."""

        PIT_LANE_MODE = 0x4
        """Mode bit mask indicating a pit lane adapter is connected."""

        LAP_COUNTER_MODE = 0x8
        """Mode bit mask indicating a lap counter is connected."""

    class Timer(namedtuple("Timer", "address timestamp sector")):
        """Response type for timer events.

        This is a :class:`collections.namedtuple` subclass with the
        following read-only attributes:

        +-------------------+-------+-----------------------------------------+
        | Attribute         | Index | Value                                   |
        +===================+=======+=========================================+
        | :attr:`address`   | 0     | Controller address (0..7)               |
        +-------------------+-------+-----------------------------------------+
        | :attr:`timestamp` | 1     | 32-bit time stamp in milleseconds       |
        +-------------------+-------+-----------------------------------------+
        | :attr:`sector`    | 2     | Sector (1 for start/finish, 2 or 3 for  |
        |                   |       | times reported by Check Lanes)          |
        +-------------------+-------+-----------------------------------------+

        """

        __slots__ = ()

    PACE_CAR_ESC_BUTTON_ID = 1
    """The Control Unit's PACE CAR/ESC button ID."""

    START_ENTER_BUTTON_ID = 2
    """The Control Unit's START/ENTER button ID."""

    SPEED_BUTTON_ID = 5
    """The Control Unit's SPEED button ID."""

    BRAKE_BUTTON_ID = 6
    """The Control Unit's BRAKE button ID."""

    FUEL_BUTTON_ID = 7
    """The Control Unit's FUEL button ID."""

    CODE_BUTTON_ID = 8
    """The Control Unit's CODE button ID."""

    def __init__(self, device, **kwargs):
        if isinstance(device, connection.Connection):
            self.__connection = device
        else:
            logger.debug("Connecting to %s", device)
            self.__connection = connection.open(device, **kwargs)
            logger.debug("Connection established")

    def close(self):
        """Close the connection to the CU."""
        logger.debug("Closing connection")
        self.__connection.close()

    def clrpos(self):
        """Clear/reset the Position Tower display."""
        self.setword(6, 0, 9)

    def ignore(self, mask):
        """Ignore the controllers represented by bitmask `mask`."""
        if mask < 0 or mask > 0xFF:
            raise ValueError("Mask out of range")
        lo, hi = mask & 0xF, mask >> 4
        self.request(bytes((0x3A, 0x30 + lo, 0x30 + hi, 0x30 + ((lo + hi) & 0xF))))

    def poll(self):
        """Poll the CU for pending messages.

        The returned value will be an instance of either
        :class:`ControlUnit.Timer` or :class:`ControlUnit.Status`,
        depending on whether any timer events are pending.

        """
        v = self.request(b"?")
        if v.startswith(b"?:"):
            # "?:", eight fuel levels, start, mode, pit mask (two nibbles),
            # display and checksum; recent CU versions report two extra
            # unknown bytes before the checksum
            if v[15] & 0xF != sum(v[1:15]) & 0xF and (
                len(v) < 18 or v[17] & 0xF != sum(v[1:17]) & 0xF
            ):
                raise protocol.ChecksumError()
            return ControlUnit.Status(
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
                _PIT[(v[12] & 0xF) | (v[13] & 0xF) << 4],
                v[14] & 0xF,
            )
        elif v.startswith(b"?"):
            # "?", address, timestamp (eight nibbles), sector and checksum
            if v[11] & 0xF != sum(v[1:11]) & 0xF:
                raise protocol.ChecksumError()
            return ControlUnit.Timer(
                (v[1] & 0xF) - 1,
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
        else:
            return None  # TODO: raise?

    def press(self, button_id):
        """Simulate pressing the CU button with the given ID."""
        if button_id < 0 or button_id > 15:
            raise ValueError("Button ID out of range")
        # the checksum of a single nibble is the nibble itself
        return self.request(bytes((0x54, 0x30 + button_id, 0x30 + button_id)))

    def request(self, buf, maxlength=None):
        """Send a message to the CU and wait for a response."""
        logger.debug("Sending message %r", buf)
        self.__connection.send(buf)
        while True:
            res = self.__connection.recv(maxlength)
            if not res:
                logger.warning("Received unknown command response")
                break
            elif res.startswith(buf[0:1]):
                break
            else:
                logger.warning("Received unexpected message %r", res)
        logger.debug("Received message %r", res)
        return res

    def reset(self):
        """Reset the CU timer."""
        self.request(b"=101")

    def setbrake(self, address, value):
        """Set the brake value for controller `address`."""
        self.setword(1, address, value, repeat=2)

    def setfuel(self, address, value):
        """Set the fuel value for controller `address`."""
        self.setword(2, address, value, repeat=2)

    def setlap(self, value):
        """Set the current lap displayed by the Position Tower."""
        if value < 0 or value > 255:
            raise ValueError("Lap value out of range")
        self.setlap_hi(value >> 4)
        self.setlap_lo(value & 0xF)

    def setlap_hi(self, value):
        """Set the high nibble of the current lap."""
        self.setword(17, 7, value)

    def setlap_lo(self, value):
        """Set the low nibble of the current lap."""
        self.setword(18, 7, value)

    def setpos(self, address, position):
        """Set the controller's position displayed by the Position Tower."""
        if position < 1 or position > 8:
            raise ValueError("Position out of range")
        self.setword(6, address, position)

    def setspeed(self, address, value):
        """Set the speed value for controller address."""
        self.setword(0, address, value, repeat=2)

    def setword(self, word, address, value, repeat=1):
        if word < 0 or word > 31:
            raise ValueError("Command word out of range")
        if address < 0 or address > 7:
            raise ValueError("Address out of range")
        if value < 0 or value > 15:
            raise ValueError("Value out of range")
        if repeat < 1 or repeat > 15:
            raise ValueError("Repeat count out of range")
        lo, hi = word & 0xF, word >> 4 | address << 1
        return self.request(
            bytes(
                (
                    0x4A,
                    0x30 + lo,
                    0x30 + hi,
                    0x30 + value,
                    0x30 + repeat,
                    0x30 + ((lo + hi + value + repeat) & 0xF),
                )
            )
        )

    def start(self):
        """Initiate the CU start sequence."""
        self.press(self.START_ENTER_BUTTON_ID)

    def version(self):
        """Retrieve the CU version as a string."""
        res = self.request(b"0")
        if res:
            # "0", four version characters and checksum
            if res[5] & 0xF != sum(res[1:5]) & 0xF:
                raise protocol.ChecksumError()
            return bytes(res[1:5]).decode()
        else:
            return None  # TODO: raise here?

    def fwu_start(self):
        """Initiate a CU firmware update."""
        # G: start update, B: control unit
        self.request(b"GB2")

    def fwu_write(self, data):
        """Write CU firmware update data."""
        if self.__connection.max_fwu_block_size is None:
            self.request(b"E" + data + bytes((0x30 + (sum(data) & 0xF),)))
        else:
            n = self.__connection.max_fwu_block_size
            for block in (data[i : i + n] for i in range(0, len(data), n)):
                self.request(b"F" + bytes((len(block),)) + block)
            self.request(b"E0")
