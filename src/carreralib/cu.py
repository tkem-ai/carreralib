import logging
from collections import namedtuple

from . import connection, protocol

logger = logging.getLogger(__name__)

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
        self.request(protocol.encode_ignore(mask))

    def poll(self):
        """Poll the CU for pending messages.

        The returned value will be an instance of either
        :class:`ControlUnit.Timer` or :class:`ControlUnit.Status`,
        depending on whether any timer events are pending.

        """
        res = self.request(protocol.encode_poll())
        if res.startswith(b"?:"):
            fuel, start, mode, pitmask, display = protocol.decode_status(res)
            return ControlUnit.Status(fuel, start, mode, _PIT[pitmask], display)
        elif res.startswith(b"?"):
            address, timestamp, sector = protocol.decode_timer(res)
            return ControlUnit.Timer(address - 1, timestamp, sector)
        else:
            return None  # TODO: raise?

    def press(self, button_id):
        """Simulate pressing the CU button with the given ID."""
        return self.request(protocol.encode_press(button_id))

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
        self.request(protocol.encode_reset())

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
        return self.request(protocol.encode_setword(word, address, value, repeat))

    def start(self):
        """Initiate the CU start sequence."""
        self.press(self.START_ENTER_BUTTON_ID)

    def version(self):
        """Retrieve the CU version as a string."""
        res = self.request(protocol.encode_version())
        if res:
            return protocol.decode_version(res)
        else:
            return None  # TODO: raise here?

    def fwu_start(self):
        """Initiate a CU firmware update."""
        self.request(protocol.encode_fwu_start())

    def fwu_write(self, data):
        """Write CU firmware update data."""
        if self.__connection.max_fwu_block_size is None:
            self.request(protocol.encode_fwu_data(data))
        else:
            n = self.__connection.max_fwu_block_size
            for block in (data[i : i + n] for i in range(0, len(data), n)):
                self.request(protocol.encode_fwu_block(block))
            self.request(protocol.encode_fwu_end())
