# Copyright (c) 2015 Stany MARCEL <stanypub@gmail.com>
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
# THE SOFTWARE.

"""Steam Controller userland driver: USB access and input decoding."""

import contextlib
from collections import deque, namedtuple
from enum import IntEnum
from struct import pack, unpack
from threading import Event, Thread
from time import sleep, time

import usb1

VENDOR_ID = 0x28DE
# Wired controller first, then the four slots of the wireless dongle.
PRODUCT_ID = [0x1102, 0x1142, 0x1142, 0x1142, 0x1142]
ENDPOINT = [3, 2, 3, 4, 5]
CONTROLIDX = [2, 1, 2, 3, 4]

HPERIOD = 0.02
LPERIOD = 0.5
DURATION = 1.0

STEAM_CONTROLLER_FORMAT = [
    ('x', 'ukn_00'),
    ('x', 'ukn_01'),
    ('B', 'status'),
    ('x', 'ukn_02'),
    ('H', 'seq'),
    ('x', 'ukn_03'),
    ('I', 'buttons'),
    ('B', 'ltrig'),
    ('B', 'rtrig'),
    ('x', 'ukn_04'),
    ('x', 'ukn_05'),
    ('x', 'ukn_06'),
    ('h', 'lpad_x'),
    ('h', 'lpad_y'),
    ('h', 'rpad_x'),
    ('h', 'rpad_y'),
    ('10x', 'ukn_07'),
    ('h', 'gpitch'),
    ('h', 'groll'),
    ('h', 'gyaw'),
    ('h', 'q1'),
    ('h', 'q2'),
    ('h', 'q3'),
    ('h', 'q4'),
    ('16x', 'ukn_08'),
]

_FORMATS, _NAMES = zip(*STEAM_CONTROLLER_FORMAT, strict=True)
_STRUCT_FORMAT = '<' + ''.join(_FORMATS)

EXITCMD = pack('>II', 0x9F046F66, 0x66210000)

SteamControllerInput = namedtuple(
    'SteamControllerInput', [name for name in _NAMES if not name.startswith('ukn_')]
)

SCI_NULL = SteamControllerInput._make(unpack(_STRUCT_FORMAT, b'\x00' * 64))


class SCStatus(IntEnum):
    INPUT = 0x01
    HOTPLUG = 0x03
    IDLE = 0x04


class SCButtons(IntEnum):
    RPADTOUCH = 0b00010000000000000000000000000000
    LPADTOUCH = 0b00001000000000000000000000000000
    RPAD = 0b00000100000000000000000000000000
    LPAD = 0b00000010000000000000000000000000  # Same for stick but without LPadTouch
    RGRIP = 0b00000001000000000000000000000000
    LGRIP = 0b00000000100000000000000000000000
    START = 0b00000000010000000000000000000000
    STEAM = 0b00000000001000000000000000000000
    BACK = 0b00000000000100000000000000000000
    A = 0b00000000000000001000000000000000
    X = 0b00000000000000000100000000000000
    B = 0b00000000000000000010000000000000
    Y = 0b00000000000000000001000000000000
    LB = 0b00000000000000000000100000000000
    RB = 0b00000000000000000000010000000000
    LT = 0b00000000000000000000001000000000
    RT = 0b00000000000000000000000100000000


class HapticPos(IntEnum):
    """Specify which pad or trig is used"""

    RIGHT = 0
    LEFT = 1


class SteamController:
    """USB driver for one Steam Controller (wired or through the wireless dongle)."""

    def __init__(self, callback, callback_args=None, keep_alive=False):
        """
        callback: function called on each USB message with the SteamController
        instance and a SteamControllerInput as first arguments

        callback_args: optional arguments passed to the callback after the
        SteamControllerInput argument

        keep_alive: keep waiting for a controller instead of failing when none
        is connected or when it disconnects
        """
        self._handle = None
        self._timer = None
        self._timer_stop = Event()
        self._cb = callback
        self._cb_args = callback_args
        self._cmsg = deque()
        self._ctx = usb1.USBContext()
        self._transfer_list = []
        self.keep_alive = keep_alive
        try:
            self._open()
        except (usb1.USBError, ValueError):
            if not keep_alive:
                raise

    def _open(self):
        found = []
        for pid, endpoint, ccidx in zip(PRODUCT_ID, ENDPOINT, CONTROLIDX, strict=True):
            handle = self._ctx.openByVendorIDAndProductID(VENDOR_ID, pid, skip_on_error=True)
            if handle is not None:
                found.append((handle, pid, endpoint, ccidx))

        if not found:
            raise ValueError('No SteamController Device found')

        claimed = False
        for i, (handle, pid, endpoint, ccidx) in enumerate(found):
            self._ccidx = ccidx
            self._handle = handle
            self._pid = pid
            self._endpoint = endpoint
            cfg = handle.getDevice()[0]

            try:
                for inter in cfg:
                    for setting in inter:
                        number = setting.getNumber()
                        if handle.kernelDriverActive(number):
                            handle.detachKernelDriver(number)
                        if (
                            setting.getClass() == 3
                            and setting.getSubClass() == 0
                            and setting.getProtocol() == 0
                            and number == i + 1
                        ):
                            handle.claimInterface(number)
                            self._number = number
                            claimed = True
            except usb1.USBErrorBusy:
                claimed = False

            if claimed:
                break

        if not claimed:
            raise ValueError('All SteamController are busy')

        self._transfer_list = []
        transfer = self._handle.getTransfer()
        transfer.setInterrupt(
            usb1.ENDPOINT_IN | self._endpoint,
            64,
            callback=self._processReceivedData,
        )
        transfer.submit()
        self._transfer_list.append(transfer)

        self._period = LPERIOD
        self._tup = None
        self._lastusb = time()

        # The wired controller only reports changes: replay the last input
        # periodically so time based effects (mouse inertia...) keep running.
        if self._pid == 0x1102:
            self._start_timer()

        # Disable Haptic auto feedback

        self._ctx.handleEvents()
        self._sendControl(pack('>I', 0x81000000))
        self._ctx.handleEvents()
        # Disable gyro
        self._sendControl(
            pack('>6I', 0x87153284, 0x03180000, 0x31020008, 0x07000707, 0x00300000, 0x2F010000)
        )
        self._ctx.handleEvents()

    def _close(self):
        self._stop_timer()
        if self._handle:
            self._sendControl(EXITCMD)
            self._handle.releaseInterface(self._number)
            self._handle.resetDevice()
            self._handle.close()
            self._handle = None

    def __del__(self):
        if hasattr(self, '_timer_stop'):
            self._close()

    def _sendControl(self, data, timeout=0):
        self._handle.controlWrite(
            request_type=0x21,
            request=0x09,
            value=0x0300,
            index=self._ccidx,
            data=data.ljust(64, b'\x00'),
            timeout=timeout,
        )

    def addExit(self):
        self._cmsg.appendleft(EXITCMD)

    def addFeedback(self, position, amplitude=128, period=0, count=1):
        """
        Add haptic feedback to be sent on next usb tick

        @param int position     haptic to use, see HapticPos
        @param int amplitude    signal amplitude from 0 to 65535
        @param int period       signal period from 0 to 65535
        @param int count        number of period to play
        """
        self._cmsg.appendleft(pack('<BBBHHH', 0x8F, 0x07, position, amplitude, period, count))

    def _processReceivedData(self, transfer):
        """Private USB async Rx function"""
        if transfer.getStatus() != usb1.TRANSFER_COMPLETED or transfer.getActualLength() != 64:
            return

        tup = SteamControllerInput._make(unpack(_STRUCT_FORMAT, transfer.getBuffer()))
        if tup.status == SCStatus.INPUT:
            self._tup = tup

        self._callback()
        transfer.submit()

    def _callback(self):
        if self._tup is None:
            return

        self._lastusb = time()

        self._invoke_callback()

        self._period = HPERIOD

    def _invoke_callback(self):
        if isinstance(self._cb_args, (list, tuple)):
            self._cb(self, self._tup, *self._cb_args)
        else:
            self._cb(self, self._tup)

    def _start_timer(self):
        self._stop_timer()
        self._timer_stop = Event()
        self._timer = Thread(target=self._timer_loop, args=(self._timer_stop,), daemon=True)
        self._timer.start()

    def _stop_timer(self):
        self._timer_stop.set()
        self._timer = None

    def _timer_loop(self, stop):
        while not stop.wait(self._period):
            self._callbackTimer()

    def _callbackTimer(self):
        elapsed = time() - self._lastusb

        if elapsed > DURATION:
            self._period = LPERIOD

        if self._tup is None or elapsed < HPERIOD:
            return

        self._invoke_callback()

    def run(self):
        """Function to run in order to process USB events"""
        if not (self._handle or self.keep_alive):
            return
        try:
            while True:
                while any(x.isSubmitted() for x in self._transfer_list):
                    self._ctx.handleEvents()
                    if self._cmsg:
                        cmsg = self._cmsg.pop()
                        if cmsg == EXITCMD and not self.keep_alive:
                            return
                        self._sendControl(cmsg)
                with contextlib.suppress(usb1.USBError):
                    self._close()
                if not self.keep_alive:
                    return
                sleep(2)
                with contextlib.suppress(usb1.USBError, ValueError):
                    self._open()
        except usb1.USBErrorInterrupted:
            pass

    def handleEvents(self):
        """Function to run in order to handle USB events"""
        if self._handle and self._ctx:
            self._ctx.handleEvents()
