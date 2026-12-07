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
from time import monotonic, sleep

import usb1

VENDOR_ID = 0x28DE
WIRED_PID = 0x1102
WIRELESS_PID = 0x1142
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
        self._replay = False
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

    @staticmethod
    def _claim(handle, ccidx):
        """Claim the controller HID interface ``ccidx``, return True on success"""
        claimed = False
        try:
            for inter in handle.getDevice()[0]:
                for setting in inter:
                    number = setting.getNumber()
                    # Detach every kernel driver (keyboard and mouse emulation)
                    if handle.kernelDriverActive(number):
                        handle.detachKernelDriver(number)
                    if (
                        not claimed
                        and number == ccidx
                        and setting.getClass() == 3
                        and setting.getSubClass() == 0
                        and setting.getProtocol() == 0
                    ):
                        handle.claimInterface(number)
                        claimed = True
        except usb1.USBErrorBusy:
            return False
        return claimed

    def _open(self):
        found = []
        for pid, endpoint, ccidx in zip(PRODUCT_ID, ENDPOINT, CONTROLIDX, strict=True):
            handle = self._ctx.openByVendorIDAndProductID(VENDOR_ID, pid, skip_on_error=True)
            if handle is not None:
                found.append((handle, pid, endpoint, ccidx))

        if not found:
            raise ValueError('No SteamController Device found')

        chosen = None
        for handle, pid, endpoint, ccidx in found:
            if chosen is None and self._claim(handle, ccidx):
                chosen = (handle, pid, endpoint, ccidx)
            else:
                handle.close()

        if chosen is None:
            raise ValueError('All SteamController are busy')

        self._handle, self._pid, self._endpoint, self._ccidx = chosen
        self._number = self._ccidx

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
        self._lastusb = monotonic()

        # The wired controller only reports changes: replay the last input
        # periodically so time based effects (mouse inertia...) keep running.
        self._replay = self._pid == WIRED_PID
        self._next_replay = self._lastusb + self._period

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
        self._replay = False
        if self._handle:
            handle, self._handle = self._handle, None
            try:
                self._sendControl(EXITCMD, handle=handle)
                handle.releaseInterface(self._number)
                # Resetting the dongle would disconnect the other controllers
                if self._pid == WIRED_PID:
                    handle.resetDevice()
            finally:
                handle.close()

    def __del__(self):
        if hasattr(self, '_handle'):
            with contextlib.suppress(usb1.USBError):
                self._close()

    def _sendControl(self, data, timeout=0, handle=None):
        (handle or self._handle).controlWrite(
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

        self._lastusb = monotonic()

        self._invoke_callback()

        self._period = HPERIOD

    def _invoke_callback(self):
        if isinstance(self._cb_args, (list, tuple)):
            self._cb(self, self._tup, *self._cb_args)
        else:
            self._cb(self, self._tup)

    def _callbackTimer(self):
        elapsed = monotonic() - self._lastusb

        if elapsed > DURATION:
            self._period = LPERIOD

        if self._tup is None or elapsed < HPERIOD:
            return

        self._invoke_callback()

    def _poll(self):
        """Handle USB events, then replay the last input if it is time to"""
        if not self._replay:
            self._ctx.handleEventsTimeout(LPERIOD)
            return

        self._ctx.handleEventsTimeout(max(0.0, self._next_replay - monotonic()))
        now = monotonic()
        if self._replay and now >= self._next_replay:
            self._callbackTimer()
            self._next_replay = now + self._period

    def run(self):
        """Function to run in order to process USB events"""
        if not (self._handle or self.keep_alive):
            return
        try:
            while True:
                while any(x.isSubmitted() for x in self._transfer_list):
                    self._poll()
                    while self._cmsg:
                        cmsg = self._cmsg.pop()
                        if cmsg == EXITCMD and not self.keep_alive:
                            # _close sends EXITCMD to switch the controller off
                            with contextlib.suppress(usb1.USBError):
                                self._close()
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

    def handleEvents(self, timeout=None):
        """
        Handle pending USB events, to be used instead of run() in custom loops

        @param float timeout    maximum wait in seconds, None to block
        """
        if self._handle and self._ctx:
            if timeout is None:
                self._ctx.handleEvents()
            else:
                self._ctx.handleEventsTimeout(timeout)

    def close(self):
        """Switch the controller off and release the USB interface"""
        with contextlib.suppress(usb1.USBError):
            self._close()
