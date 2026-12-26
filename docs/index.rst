:mod:`carreralib` --- Python interface to Carrera® DIGITAL 124/132 slotcar systems
==================================================================================

.. module:: carreralib

This module provides a Python interface to Carrera® DIGITAL 124/132
slotcar systems connected via a serial (cable) connection.

.. code-block:: pycon

   >>> from carreralib import ControlUnit
   >>> cu = ControlUnit('/dev/ttyUSB0')
   >>> cu.version()
   '5337'
   >>> cu.poll()
   Status(fuel=(14, 14, 14, 14, 14, 14, 0, 0), start=0, mode=6,
          pit=(False, False, False, False, False, False, False, False),
          display=8)
   >>> cu.start()
   >>> cu.poll()
   Status(fuel=(14, 14, 14, 14, 14, 14, 0, 0), start=1, mode=6,
          pit=(False, False, False, False, False, False, False, False),
          display=8)
   >>> cu.start()
   >>> cu.poll()
   Timer(address=1, timestamp=105295, sector=1)
   >>> cu.poll()
   Timer(address=0, timestamp=105410, sector=1)


Demo RMS
------------------------------------------------------------------------

For demonstration purposes, the :mod:`carreralib` module can be used
from the command line to run a simple curses-based race management
system (RMS)::

  python -m carreralib /dev/ttyUSB0

.. image:: rms.png
    :width: 569
    :height: 182

Within the RMS, use the space key to start or pause a race, ``R`` to
reset a race, and ``Q`` to quit.

When called without a device name or path, this will list command line
options and the serial or Bluetooth devices that a Control Unit may be
connected to, e.g. on Linux::

  $ python -m carreralib
  usage: python -m carreralib [-h] [-l LOGFILE] [-t TIMEOUT] [-v] [DEVICE]

  positional arguments:
    DEVICE                the Control Unit device, e.g. a serial port or MAC address

  options:
    -h, --help            show this help message and exit
    -l LOGFILE, --logfile LOGFILE
                          where to write log messages
    -t TIMEOUT, --timeout TIMEOUT
                          maximum time in seconds to wait for Control Unit
    -v, --verbose         write more log messages

  devices:
    /dev/ttyUSB0	USB-Serial Controller

On Windows, this will show the respective COM port::

  devices:
    COM3                Prolific USB-to-Serial Comm Port (COM3)

If a Carrera AppConnect® Bluetooth device is found, this will show the
Bluetooth MAC address of the device instead::

  devices:
    C6:34:FA:1D:1D:5D   Control_Unit

So instead of ``/dev/ttyUSB0``, specify the respective COM port on
Windows, or the Bluetooth MAC address (e.g. ``C6:34:FA:1D:1D:5D``)
when using Carrera AppConnect®.


Control Unit Firmware
------------------------------------------------------------------------

To show the current firmware version of your Control Unit, use::

  python -m carreralib.fw /dev/ttyUSB0

.. note::

  Trying to update the firmware of your Control Unit is a potentially
  dangerous operation that may wreck your hardware.  Use at your own
  risk!

To upgrade (or downgrade) your Control Unit's firmware, given an ASCII
firmware file, use::

  python -m carreralib.fw /dev/ttyUSB0 digital_blackbox_NF_V337.HMF

.. note::

  Control Unit firmware are the intellectual property of Carrera Toys
  GmbH, and are only provided by the copyright holders.  Please do
  *not* ask for firmware files here!


API
------------------------------------------------------------------------

The :class:`ControlUnit` class encapsulates a connection to a Carrera®
DIGITAL 124/132 Control Unit (CU) and provides all the features needed
to implement a custom race management system (RMS).

Note that :class:`ControlUnit` uses zero-based controller addresses, so
:const:`0` corresponds to controller #1, :const:`6` is the address the
autonomous car, and :const:`7` the address of the pace car.


.. autoclass:: ControlUnit
   :members:

   `device` should name a serial port, e.g. ``/dev/ttyUSB0`` on
   GNU/Linux or ``COM3`` on Windows.  Additional keyword arguments
   will be passed to the underlying :class:`Connection` object.


Connection Module
------------------------------------------------------------------------

This module is mostly of interest to developers who want to create
their own connection implementation, for example to use a Bluetooth
implementation.

.. automodule:: carreralib.connection
   :members:


Protocol Module
------------------------------------------------------------------------

.. module:: carreralib.protocol

This module provides utility functions for dealing with the Carrera®
DIGITAL 124/132 protocol, which is described in `Control Unit
Protocol`_.

.. autofunction:: pack

   Similar to :func:`struct.pack`, this function performs conversion
   between Python values and binary protocol data.  Format strings may
   contain the following characters:

   +------------+----------------------------+--------------------------------+
   | Format     | Python type                | Value                          |
   +============+============================+================================+
   | :const:`B` | :class:`int`               | unsigned byte                  |
   +------------+----------------------------+--------------------------------+
   | :const:`c` | :class:`bytes` of length 1 | a single ASCII character       |
   +------------+----------------------------+--------------------------------+
   | :const:`C` | no value                   | check sum                      |
   +------------+----------------------------+--------------------------------+
   | :const:`I` | :class:`int`               | 32-bit unsigned integer        |
   +------------+----------------------------+--------------------------------+
   | :const:`r` | :class:`int`               | "raw" unsigned byte (BLE only) |
   +------------+----------------------------+--------------------------------+
   | :const:`s` | :class:`bytes`             | ASCII string                   |
   +------------+----------------------------+--------------------------------+
   | :const:`x` | no value                   | padding/ignored                |
   +------------+----------------------------+--------------------------------+
   | :const:`Y` | :class:`int`               | nibble or *nybble*             |
   +------------+----------------------------+------------------------------+-+

   As with :func:`struct.pack`, a format character may be preceded by
   an integral count.  For the :const:`s` format character, the count
   is interpreted as the length of the bytes.  For the :const:`C`
   format character, the count is interpreted as an *offset* in the
   generated buffer from which the checksum should be calculated.  For
   the other format characters, the count is simply interpreted as a
   repeat count.


.. autofunction:: unpack


.. autofunction:: chksum


Control Unit Protocol
------------------------------------------------------------------------

This section describes how the messages exchanged with a Control Unit
are constructed.  It summarizes the protocol description published by
Stephan Heß at slotbaer_ (*CU Rundenzähler-Protokoll*, updated in
2019 for Control Units reporting version 5337), and notes where
:mod:`carreralib` differs from it.  Firmware update messages are not
covered.

.. warning::

   According to that description, the Control Unit's PC Unit socket
   uses TTL/CMOS levels, not RS-232 levels, and also carries the
   transformer voltage.  A common USB to RS-232 converter or a wrongly
   wired plug may destroy the Control Unit.  See the original
   description for the pin assignment.


Serial Connection
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The serial connection uses 19200 baud, 8 data bits, no parity and 1
stop bit.  The computer controls the communication:  The Control Unit
only sends data in reply to a request, so the computer has to poll it
continuously.


Frames
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Every request starts with a quotation mark (``"``), followed by a
single command character.  There are commands for reading and commands
for writing data.

For a *read* command, the Control Unit replies with the command
character, the data, a checksum and a closing dollar sign (``$``).
The computer may acknowledge the reply with another ``$``, but this
can be left out.  For example, requesting the version:

==========  ===========  ==========================================
Sender      Characters   Meaning
==========  ===========  ==========================================
Computer    ``"0``       quotation mark and command character
CU          ``05321;$``  command character, data ``5321``,
                         checksum ``;`` and ``$``
Computer    ``$``        acknowledgement (optional)
==========  ===========  ==========================================

For a *write* command, the Control Unit first repeats the command
character.  The computer then sends the data, a checksum and ``$``,
which the Control Unit acknowledges with a final ``$``.  For example,
ignoring all controllers:

==========  ===========  ==========================================
Sender      Characters   Meaning
==========  ===========  ==========================================
Computer    ``":``       quotation mark and command character
CU          ``:``        command character repeated
Computer    ``??>$``     data ``??``, checksum ``>`` and ``$``
CU          ``$``        acknowledgement
==========  ===========  ==========================================

If the Control Unit does not know a command, it replies with a single
number sign (``#``).

:mod:`carreralib` does not wait for the Control Unit to repeat the
command character:  Its serial connection sends the quotation mark,
the whole message and ``$`` at once, for read commands as well, and
then reads up to the next ``$`` or ``#``.  A message passed to
:meth:`ControlUnit.request` or :meth:`Connection.send` therefore
consists of the command character, the data and the checksum, without
any delimiters; the same holds for the messages returned.  The reply
to a write command is just the repeated command character, and the
reply to an unknown command is empty.


Values
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Data characters are either plain ASCII characters, like the four
digits of the version, or they represent binary values.  Only the
lower four bits of such a character are used, so each of the sixteen
characters from ``0`` (:const:`0x30`) to ``?`` (:const:`0x3F`) stands
for one *nibble*:

=========  ======================================================
Value      Characters
=========  ======================================================
0 to 9     ``0`` to ``9``
10 to 15   ``:``, ``;``, ``<``, ``=``, ``>`` and ``?``
=========  ======================================================

A byte is sent as two characters, the lower nibble first.  Values
longer than a byte are sent starting with their most significant byte,
each byte still with its lower nibble first.  For example, the byte
:const:`0xA6` is sent as ``6:``, and the 32-bit value
:const:`0x000373EF` as ``003037?>``.

The format characters of :func:`carreralib.protocol.pack` and
:func:`carreralib.protocol.unpack` correspond to these encodings:
:const:`c` and :const:`s` for ASCII characters, :const:`Y` for a
nibble, :const:`B` for a byte, :const:`I` for a 32-bit value, and
:const:`C` for the checksum.


Checksum
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The checksum is calculated from all data characters, i.e. without the
command character:  Add their lower four bits, keep only the lower
four bits of the sum, and send the result as a nibble.

For the version reply ``05321;``, the data characters are ``5``,
``3``, ``2`` and ``1``.  Their sum is 11 or :const:`0xB`, which is
sent as ``;`` (:const:`0x3B`).

.. doctest::

   >>> from carreralib import protocol
   >>> protocol.chksum(b"5321")
   11
   >>> protocol.unpack("x4sC", b"05321;")
   (b'5321',)
   >>> protocol.pack("cBC", b":", 0xFF)
   b':??>'

Since the count of the :const:`C` format character is the offset from
which the checksum is calculated, and defaults to :const:`1`, the
command character is left out.


Commands
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The following commands are described for the Control Unit.  Each
letter in the *Data* column stands for one character, and :const:`P`
for the checksum.

.. list-table::
   :header-rows: 1
   :widths: 10 10 25 55

   * - Command
     - Type
     - Data
     - Description
   * - ``0``
     - read
     - ``NNNNP``
     - Version, as four ASCII digits, e.g. ``5337``.  See
       :meth:`ControlUnit.version`.
   * - ``?``
     - read
     - ``ATTTTTTTTSP``
     - Timer event, if a car has passed a sensor since the last
       request.  See :meth:`ControlUnit.poll`.
   * - ``?``
     - read
     - ``:FFFFFFFFLMBBDP``
     - Status, if no timer event is pending.  Recent Control Units
       send two more characters before the checksum.
   * - ``J``
     - write
     - ``BBVRP``
     - Send a programming data word to the cars via the track.  See
       :meth:`ControlUnit.setword`.
   * - ``:``
     - write
     - ``MMP``
     - Ignore the controllers given by a bit mask.  See
       :meth:`ControlUnit.ignore`.
   * - ``=``
     - write
     - ``101``
     - Start of race:  Reset the timer to zero.  See
       :meth:`ControlUnit.reset`.
   * - ``T``
     - write
     - ``XP``
     - Press the button with ID :const:`X`.  See
       :meth:`ControlUnit.press`.

A **timer event** consists of the following data:

:const:`A`
   The controller address as a nibble from 1 to 8, with 7 for the
   autonomous car and 8 for the pace car.  :meth:`ControlUnit.poll`
   subtracts one from it.

:const:`TTTTTTTT`
   The current value of a 32-bit timer, which runs at 1 kHz.  The
   difference of two successive values for the same car is its lap
   time in milliseconds.

:const:`S`
   The sensor group or sector.  The sensors of group 1 form the
   start/finish line; groups 2 and 3 may be used for intermediate
   times.

For example, the reply ``?2003037?>1=`` reports the timer value
226287 for controller #2 at the start/finish line:

.. doctest::

   >>> protocol.unpack("xYIYC", b"?2003037?>1=")
   (2, 226287, 1)

A **status** reply starts with a colon (``:``), which stands for the
value 10 and tells it apart from a timer event, since there is no car
with that number.  It is followed by:

:const:`FFFFFFFF`
   The fuel levels as eight nibbles, from 0 for empty to 15 for a
   full tank, in the order of the controller addresses.  The
   description only assigns the first six of them to the cars; the
   last two were always found to be zero.

:const:`L`
   The start light indicator from 0 to 9.  0 means that a race is
   running.  It is 1 after the start button was pressed once, with
   all lights on.  After the button is pressed again, it counts from
   2 (one light on) to 7 and then changes to 0.  After a false start,
   8 and shortly afterwards 9 is reported, but not the car that
   caused it.

:const:`M`
   The fuel mode:  0 if switched off, 1 for normal mode, 2 for real
   mode.  4 is added if a pit lane adapter is connected, and 8 if a
   lap counter is connected.

:const:`BB`
   A byte with one bit for each controller address, which is set if
   the car is in a pit lane with a pit lane adapter, i.e. if it is
   able to refuel.

:const:`D`
   6 or 8, depending on whether the Position Tower should display
   six or eight cars.

Recent Control Units send two more characters after that, which seem
to be always zero and whose purpose is unknown.
:meth:`ControlUnit.poll` accepts both forms.

For example, the status reply with six full tanks during a race, in
real mode with a pit lane adapter:

.. doctest::

   >>> protocol.unpack("2x8YYYBYC", b"?:>>>>>>0006008<")
   (14, 14, 14, 14, 14, 14, 0, 0, 0, 6, 0, 8)

Note that the colon is part of the data, so it is included in the
checksum.

A **programming data word** is not processed by the Control Unit
itself, but sent to the cars via the track.  Its data consists of:

:const:`BB`
   A byte with the command in its lower five bits and the controller
   address in its upper three bits.

:const:`V`
   The value for the command as a nibble.

:const:`R`
   How often the data word should be repeated.

For example, command 6 with value 9 for address 0 resets the lap and
position display, and command 6 with value 4 for address 5 shows that
car in fourth position:

.. doctest::

   >>> protocol.pack("cBYYC", b"J", 6, 9, 1)
   b'J60910'
   >>> protocol.pack("cBYYC", b"J", 6 | 5 << 5, 4, 1)
   b'J6:415'

For the **ignore** command, bit 0 of the mask stands for controller
address 0 and so on.  Timer events of the cars whose bits are set are
not reported, while the timer itself keeps running.  The start light
resets the mask to zero.

The **start of race** command was originally described with the data
``1`` and without a checksum.  With the 2019 update it has the data
``10`` and the checksum ``1``, which is what :mod:`carreralib` sends.

For the **button** command, 1 stands for the PACE CAR button, which
starts or recalls the pace car, and 2 for the START button, which
stops all cars and turns on all start lights, or begins the start
sequence.  The other button IDs :class:`ControlUnit` provides are not
part of that description.


Bluetooth LE
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Carrera AppConnect® connects the Control Unit's serial interface to
Bluetooth LE.  It provides a single service with two characteristics:

.. list-table::
   :header-rows: 1
   :widths: 55 45

   * - UUID
     - Purpose
   * - ``39DF7777-B1B4-B90B-57F1-7144AE4E4A6A``
     - The service.
   * - ``39DF8888-B1B4-B90B-57F1-7144AE4E4A6A``
     - Written to send data to the Control Unit.  Writes are not
       confirmed.
   * - ``39DF9999-B1B4-B90B-57F1-7144AE4E4A6A``
     - Notifies about data received from the Control Unit.

The data exchanged is almost the same as with a serial connection,
with these differences:

- The quotation mark at the start of a request is left out.

- A write command is sent at once, together with its data, without
  waiting for the Control Unit to repeat the command character.

- No ``$`` is sent to acknowledge a write command, only the repeated
  command character.

In :mod:`carreralib`, the Bluetooth LE connection writes a message
as it is, without a quotation mark and without ``$``.  Notifications
ending with ``$`` arrive without the command character, which the
connection restores, so that messages look the same for both kinds of
connection.

.. _slotbaer: http://www.slotbaer.de/
