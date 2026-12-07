# The MIT License (MIT)
#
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

"""uinput devices (gamepad, mouse, keyboard) backed by the libuinput C helper."""

import ctypes
import functools
import math
import os
import time
from collections import deque
from enum import IntEnum

from steamcontroller.cheader import defines
from steamcontroller.tools import get_so_extensions

# Get all defines from Linux headers
if os.path.exists('/usr/include/linux/input-event-codes.h'):
    CHEAD = defines('/usr/include', 'linux/input-event-codes.h')
else:
    CHEAD = defines('/usr/include', 'linux/input.h')

# Keys enum contains all keys and button from linux/uinput.h (KEY_* BTN_*)
Keys = IntEnum('Keys', {k: v for k, v in CHEAD.items() if k.startswith(('KEY_', 'BTN_'))})
# KeysOnly enum contains all keys from linux/uinput.h (KEY_*)
KeysOnly = IntEnum('KeysOnly', {k: v for k, v in CHEAD.items() if k.startswith('KEY_')})

# Axes enum contains all axes from linux/uinput.h (ABS_*)
Axes = IntEnum('Axes', {k: v for k, v in CHEAD.items() if k.startswith('ABS_')})

# Rels enum contains all rels from linux/uinput.h (REL_*)
Rels = IntEnum('Rels', {k: v for k, v in CHEAD.items() if k.startswith('REL_')})

# Scan codes for each key (taken from a logitech keyboard)
scans = {
    Keys.KEY_ESC: 0x70029,
    Keys.KEY_F1: 0x7003A,
    Keys.KEY_F2: 0x7003B,
    Keys.KEY_F3: 0x7003C,
    Keys.KEY_F4: 0x7003D,
    Keys.KEY_F5: 0x7003E,
    Keys.KEY_F6: 0x7003F,
    Keys.KEY_F7: 0x70040,
    Keys.KEY_F8: 0x70041,
    Keys.KEY_F9: 0x70042,
    Keys.KEY_F10: 0x70043,
    Keys.KEY_F11: 0x70044,
    Keys.KEY_F12: 0x70045,
    Keys.KEY_SYSRQ: 0x70046,
    Keys.KEY_SCROLLLOCK: 0x70047,
    Keys.KEY_PAUSE: 0x70048,
    Keys.KEY_GRAVE: 0x70035,
    Keys.KEY_1: 0x7001E,
    Keys.KEY_2: 0x7001F,
    Keys.KEY_3: 0x70020,
    Keys.KEY_4: 0x70021,
    Keys.KEY_5: 0x70022,
    Keys.KEY_6: 0x70023,
    Keys.KEY_7: 0x70024,
    Keys.KEY_8: 0x70025,
    Keys.KEY_9: 0x70026,
    Keys.KEY_0: 0x70027,
    Keys.KEY_MINUS: 0x7002D,
    Keys.KEY_EQUAL: 0x7002E,
    Keys.KEY_BACKSPACE: 0x7002A,
    Keys.KEY_TAB: 0x7002B,
    Keys.KEY_Q: 0x70014,
    Keys.KEY_W: 0x7001A,
    Keys.KEY_E: 0x70008,
    Keys.KEY_R: 0x70015,
    Keys.KEY_T: 0x70017,
    Keys.KEY_Y: 0x7001C,
    Keys.KEY_U: 0x70018,
    Keys.KEY_I: 0x7000C,
    Keys.KEY_O: 0x70012,
    Keys.KEY_P: 0x70013,
    Keys.KEY_LEFTBRACE: 0x7002F,
    Keys.KEY_RIGHTBRACE: 0x70030,
    Keys.KEY_ENTER: 0x70028,
    Keys.KEY_CAPSLOCK: 0x70039,
    Keys.KEY_A: 0x70004,
    Keys.KEY_S: 0x70016,
    Keys.KEY_D: 0x70007,
    Keys.KEY_F: 0x70009,
    Keys.KEY_G: 0x7000A,
    Keys.KEY_H: 0x7000B,
    Keys.KEY_J: 0x7000D,
    Keys.KEY_K: 0x7000E,
    Keys.KEY_L: 0x7000F,
    Keys.KEY_SEMICOLON: 0x70033,
    Keys.KEY_APOSTROPHE: 0x70034,
    Keys.KEY_BACKSLASH: 0x70032,
    Keys.KEY_LEFTSHIFT: 0x700E1,
    Keys.KEY_102ND: 0x70064,
    Keys.KEY_Z: 0x7001D,
    Keys.KEY_X: 0x7001B,
    Keys.KEY_C: 0x70006,
    Keys.KEY_V: 0x70019,
    Keys.KEY_B: 0x70005,
    Keys.KEY_N: 0x70011,
    Keys.KEY_M: 0x70010,
    Keys.KEY_COMMA: 0x70036,
    Keys.KEY_DOT: 0x70037,
    Keys.KEY_SLASH: 0x70038,
    Keys.KEY_RIGHTSHIFT: 0x700E5,
    Keys.KEY_LEFTCTRL: 0x700E0,
    Keys.KEY_LEFTMETA: 0x700E3,
    Keys.KEY_LEFTALT: 0x700E2,
    Keys.KEY_SPACE: 0x7002C,
    Keys.KEY_RIGHTALT: 0x700E6,
    Keys.KEY_RIGHTMETA: 0x700E7,
    Keys.KEY_COMPOSE: 0x70065,
    Keys.KEY_RIGHTCTRL: 0x700E4,
    Keys.KEY_INSERT: 0x70049,
    Keys.KEY_HOME: 0x7004A,
    Keys.KEY_PAGEUP: 0x7004B,
    Keys.KEY_DELETE: 0x7004C,
    Keys.KEY_END: 0x7004D,
    Keys.KEY_PAGEDOWN: 0x7004E,
    Keys.KEY_UP: 0x70052,
    Keys.KEY_LEFT: 0x70050,
    Keys.KEY_DOWN: 0x70051,
    Keys.KEY_RIGHT: 0x7004F,
    Keys.KEY_NUMLOCK: 0x70053,
    Keys.KEY_KPSLASH: 0x70054,
    Keys.KEY_KPASTERISK: 0x70055,
    Keys.KEY_KPMINUS: 0x70056,
    Keys.KEY_KP7: 0x7005F,
    Keys.KEY_KP8: 0x70060,
    Keys.KEY_KP9: 0x70061,
    Keys.KEY_KPPLUS: 0x70057,
    Keys.KEY_KP4: 0x7005C,
    Keys.KEY_KP5: 0x7005D,
    Keys.KEY_KP6: 0x7005E,
    Keys.KEY_KP1: 0x70059,
    Keys.KEY_KP2: 0x7005A,
    Keys.KEY_KP3: 0x7005B,
    Keys.KEY_KPENTER: 0x70058,
    Keys.KEY_KP0: 0x70062,
    Keys.KEY_KPDOT: 0x70063,
    Keys.KEY_CONFIG: 0xC0183,
    Keys.KEY_PLAYPAUSE: 0xC00CD,
    Keys.KEY_MUTE: 0xC00E2,
    Keys.KEY_VOLUMEDOWN: 0xC00EA,
    Keys.KEY_VOLUMEUP: 0xC00E9,
    Keys.KEY_HOMEPAGE: 0xC0223,
    Keys.KEY_PREVIOUSSONG: 0xC00F0,
    Keys.KEY_NEXTSONG: 0xC00F1,
    Keys.KEY_BACK: 0xC00F2,
    Keys.KEY_FORWARD: 0xC00F3,
}


# uinput_init error codes (see uinput.c)
_INIT_ERRORS = {
    -1: 'open /dev/uinput',
    -2: 'enable key events',
    -3: 'set key bit',
    -4: 'enable abs events',
    -5: 'set abs bit',
    -6: 'enable rel events',
    -7: 'set rel bit',
    -8: 'enable msc events',
    -9: 'set msc scan bit',
    -10: 'enable rep events',
    -11: 'write device description',
    -12: 'create device',
}


@functools.cache
def _load_lib():
    """Load the libuinput helper once and declare its C prototypes."""
    here = os.path.dirname(os.path.abspath(__file__))
    possible_paths = [os.path.join(here, 'libuinput' + ext) for ext in get_so_extensions()]
    path = next((path for path in possible_paths if os.path.exists(path)), None)
    if not path:
        raise OSError("Can't find libuinput. searched at:\n {}".format('\n'.join(possible_paths)))

    lib = ctypes.CDLL(path, use_errno=True)
    u16, s32, c_int = ctypes.c_uint16, ctypes.c_int32, ctypes.c_int
    u16p, s32p = ctypes.POINTER(u16), ctypes.POINTER(s32)
    prototypes = {
        'uinput_init': (
            c_int,
            [
                c_int,
                u16p,
                c_int,
                u16p,
                s32p,
                s32p,
                s32p,
                s32p,
                c_int,
                u16p,
                c_int,
                u16,
                u16,
                u16,
                ctypes.c_char_p,
            ],
        ),
        'uinput_key': (c_int, [c_int, u16, s32]),
        'uinput_abs': (c_int, [c_int, u16, s32]),
        'uinput_rel': (c_int, [c_int, u16, s32]),
        'uinput_scan': (c_int, [c_int, s32]),
        'uinput_set_delay_period': (c_int, [c_int, s32, s32]),
        'uinput_syn': (c_int, [c_int]),
        'uinput_destroy': (None, [c_int]),
    }
    for name, (restype, argtypes) in prototypes.items():
        func = getattr(lib, name)
        func.restype = restype
        func.argtypes = argtypes
    return lib


class UInput:
    """
    UInput class permits to create an uinput device.

    See Gamepad, Mouse, Keyboard for examples
    """

    def __init__(self, vendor, product, version, name, keys, axes, rels, keyboard=False):
        self._lib = None
        self._k = list(keys)
        if not axes:
            self._a, self._amin, self._amax, self._afuzz, self._aflat = [[]] * 5
        else:
            self._a, self._amin, self._amax, self._afuzz, self._aflat = zip(*axes, strict=True)

        self._r = list(rels)
        self._managed_keys = frozenset(self._k)
        self._managed_axes = frozenset(self._a)
        self._managed_rels = frozenset(self._r)
        self.vendor = vendor
        self.product = product
        self.name = name
        self.version = version
        self.keyboard = keyboard
        self._fd = None

    def _get_lib(self):
        if not self._lib:
            self._lib = _load_lib()
        return self._lib

    def createDevice(self):
        """Create the uinput device, raise OSError on failure"""
        lib = self._get_lib()

        def array(ctype, values):
            return (ctype * len(values))(*values)

        fd = lib.uinput_init(
            len(self._k),
            array(ctypes.c_uint16, self._k),
            len(self._a),
            array(ctypes.c_uint16, self._a),
            array(ctypes.c_int32, self._amin),
            array(ctypes.c_int32, self._amax),
            array(ctypes.c_int32, self._afuzz),
            array(ctypes.c_int32, self._aflat),
            len(self._r),
            array(ctypes.c_uint16, self._r),
            int(self.keyboard),
            self.vendor,
            self.product,
            self.version,
            self.name,
        )
        if fd < 0:
            err = ctypes.get_errno()
            step = _INIT_ERRORS.get(fd, 'unknown step')
            raise OSError(
                err, f'Cannot create uinput device {self.name!r} ({step}): {os.strerror(err)}'
            )
        self._fd = fd

    def destroyDevice(self):
        if self._fd is not None:
            self._get_lib().uinput_destroy(self._fd)
            self._fd = None

    def _device_fd(self):
        if self._fd is None:
            self.createDevice()
        return self._fd

    def keyEvent(self, key, val):
        """
        Generate a key or btn event

        @param int key          key or btn event (KEY_* or BTN_*)
        @param int val          event value
        """
        self._get_lib().uinput_key(self._device_fd(), key, val)

    def axisEvent(self, axis, val):
        """
        Generate a abs event (joystick/pad axes)

        @param int axis         abs event (ABS_*)
        @param int val          event value
        """
        self._get_lib().uinput_abs(self._device_fd(), axis, val)

    def relEvent(self, rel, val):
        """
        Generate a rel event (mouse move)

        @param int rel          rel event (REL_*)
        @param int val          event value
        """
        self._get_lib().uinput_rel(self._device_fd(), rel, val)

    def scanEvent(self, val):
        """
        Generate a scan event (MSC_SCAN)

        @param int val          scan event value (scancode)
        """
        self._get_lib().uinput_scan(self._device_fd(), val)

    def synEvent(self):
        """Generate a syn event"""
        self._get_lib().uinput_syn(self._device_fd())

    def setDelayPeriod(self, delay, period):
        """
        Update delay period values for keyboard

        @param int delay        delay in ms
        @param int period       period is ms
        """
        self._get_lib().uinput_set_delay_period(self._device_fd(), delay, period)

    def created(self):
        """Return True if the uinput device exists"""
        return self._fd is not None

    def axes(self):
        """Return the managed axes (ABS_*)"""
        return list(self._a)

    def keyManaged(self, ev):
        return ev in self._managed_keys

    def axisManaged(self, ev):
        return ev in self._managed_axes

    def relManaged(self, ev):
        return ev in self._managed_rels

    def __del__(self):
        if getattr(self, '_fd', None) is not None:
            self.destroyDevice()


class Gamepad(UInput):
    """Gamepad uinput class, create a gamepad device"""

    def __init__(self):
        super().__init__(
            vendor=0x28DE,
            product=0xFFFF,
            version=0x001,
            name=b"Steam Controller Gamepad",
            keys=[
                Keys.BTN_START,
                Keys.BTN_MODE,
                Keys.BTN_SELECT,
                Keys.BTN_A,
                Keys.BTN_B,
                Keys.BTN_X,
                Keys.BTN_Y,
                Keys.BTN_TL,
                Keys.BTN_TR,
                Keys.BTN_TL2,
                Keys.BTN_TR2,
                Keys.BTN_THUMBL,
                Keys.BTN_THUMBR,
                Keys.BTN_BACK,
                Keys.BTN_FORWARD,
            ],
            axes=[
                (Axes.ABS_X, -32768, 32767, 16, 128),
                (Axes.ABS_Y, -32768, 32767, 16, 128),
                (Axes.ABS_RX, -32768, 32767, 16, 128),
                (Axes.ABS_RY, -32768, 32767, 16, 128),
                (Axes.ABS_Z, 0, 255, 0, 0),
                (Axes.ABS_RZ, 0, 255, 0, 0),
                (Axes.ABS_HAT0X, -1, 1, 0, 0),
                (Axes.ABS_HAT0Y, -1, 1, 0, 0),
            ],
            rels=[],
        )


class Mouse(UInput):
    """
    Mouse uinput class, create a mouse device

    moveEvent can emulate free ball rotation of a track ball
    updateParams permit to upgrade ball model and move scale
    """

    DEFAULT_FRICTION = 10.0
    DEFAULT_XSCALE = 0.006
    DEFAULT_YSCALE = 0.006

    DEFAULT_MEAN_LEN = 10

    # Gives the same deceleration as the mouse ball with the default scroll ball
    DEFAULT_SCR_FRICTION = 0.625
    DEFAULT_SCR_XSCALE = 0.0005
    DEFAULT_SCR_YSCALE = 0.0005

    DEFAULT_SCR_MEAN_LEN = 10

    def __init__(self):
        super().__init__(
            vendor=0x28DE,
            product=0x1142,
            version=1,
            name=b"Steam Controller Mouse",
            keys=[Keys.BTN_LEFT, Keys.BTN_RIGHT, Keys.BTN_MIDDLE, Keys.BTN_SIDE, Keys.BTN_EXTRA],
            axes=[],
            rels=[Rels.REL_X, Rels.REL_Y, Rels.REL_WHEEL, Rels.REL_HWHEEL],
        )
        self._dx = 0.0
        self._dy = 0.0
        self._xvel = 0.0
        self._yvel = 0.0
        self._lastTime = time.monotonic()
        self.updateParams()

        self._scr_dx = 0.0
        self._scr_dy = 0.0
        self._scr_xvel = 0.0
        self._scr_yvel = 0.0
        self._scr_lastTime = time.monotonic()
        self.updateScrollParams()

    def updateParams(
        self,
        mass=80.0,
        r=0.02,
        friction=DEFAULT_FRICTION,
        ampli=65536,
        degree=40.0,
        xscale=DEFAULT_XSCALE,
        yscale=DEFAULT_YSCALE,
        mean_len=DEFAULT_MEAN_LEN,
    ):
        """
        Update Movement parameters

        @param float mass       mass in g of the ball
        @param float r          radius in m of the ball
        @param float friction   constant friction force applied to the ball
        @param int ampli        integer amplitude for move from border to border
        @param float degree     degree of rotation of the ball for move from border to border
        @param float xscale     scale applied on move param to input event on-x axis
        @param float yscale     scale applied on move param to input event on-y axis
        """
        self._xscale = xscale
        self._yscale = yscale

        self._ampli = ampli
        self._degree = degree
        self._radscale = (degree * math.pi / 180) / ampli
        self._mass = mass
        self._friction = friction
        self._rad = r
        self._I = (2 * self._mass * self._rad**2) / 5.0
        self._acc = self._rad * self._friction / self._I

        self._xvel_dq = deque(maxlen=mean_len)
        self._yvel_dq = deque(maxlen=mean_len)

    def updateScrollParams(
        self,
        mass=20.0,
        r=0.005,
        friction=DEFAULT_SCR_FRICTION,
        ampli=65536,
        degree=120.0,
        xscale=DEFAULT_SCR_XSCALE,
        yscale=DEFAULT_SCR_YSCALE,
        mean_len=DEFAULT_SCR_MEAN_LEN,
    ):
        """
        Update Scroll parameters

        @param float mass       mass in g of the ball
        @param float r          radius in m of the ball
        @param float friction   constat friction force applied to the ball
        @param int ampli        integer amplitude for move from border to border
        @param float degree     degree of rotation of the ball for move from border to border
        @param float xscale     scale applied on move param to input event on x-axis
        @param float yscale     scale applied on move param to input event on y-axis
        """
        self._scr_xscale = xscale
        self._scr_yscale = yscale
        self._scr_ampli = ampli
        self._scr_degree = degree
        self._scr_radscale = (degree * math.pi / 180) / ampli
        self._scr_mass = mass
        self._scr_friction = friction
        self._scr_r = r
        self._scr_I = (2 * self._scr_mass * self._scr_r**2) / 5.0
        self._scr_a = self._scr_r * self._scr_friction / self._scr_I

        self._scr_xvel_dq = deque(maxlen=mean_len)
        self._scr_yvel_dq = deque(maxlen=mean_len)

    def moveEvent(self, dx=0, dy=0, free=False):
        """
        Generate move events from parameters and displacement

        @param int dx           delta movement from last call on x-axis
        @param int dy           delta movement from last call on y-axis
        @param bool free        set to true for free ball move

        @return float           absolute distance moved this tick
        """
        # Compute time step
        _tmp = time.monotonic()
        dt = _tmp - self._lastTime
        self._lastTime = _tmp

        def _genevt():
            _syn = False
            if int(self._dx):
                self.relEvent(rel=Rels.REL_X, val=int(self._dx))
                self._dx -= int(self._dx)
                _syn = True
            if int(self._dy):
                self.relEvent(rel=Rels.REL_Y, val=int(self._dy))
                self._dy -= int(self._dy)
                _syn = True
            if _syn:
                self.synEvent()

        if not free:
            # Compute mouse movement from integer part of d * scale
            self._dx += dx * self._xscale
            self._dy += dy * self._yscale

            _genevt()

            # Compute instant velocity
            try:
                self._xvel = sum(self._xvel_dq) / len(self._xvel_dq)
                self._yvel = sum(self._yvel_dq) / len(self._yvel_dq)
            except ZeroDivisionError:
                self._xvel = 0.0
                self._yvel = 0.0

            if dt > 0:
                self._xvel_dq.append(dx * self._radscale / dt)
                self._yvel_dq.append(dy * self._radscale / dt)

        else:
            # Free movement update velocity and compute movement
            self._xvel_dq.clear()
            self._yvel_dq.clear()

            _hyp = math.sqrt((self._xvel**2) + (self._yvel**2))
            if _hyp:
                _ax = self._acc * (abs(self._xvel) / _hyp)
                _ay = self._acc * (abs(self._yvel) / _hyp)
            else:
                _ax = self._acc
                _ay = self._acc

            # Cap friction deceleration
            _dvx = min(abs(self._xvel), _ax * dt)
            _dvy = min(abs(self._yvel), _ay * dt)

            # Compute new velocity
            _xvel = self._xvel - math.copysign(_dvx, self._xvel)
            _yvel = self._yvel - math.copysign(_dvy, self._yvel)

            # Compute displacement
            dx = (((_xvel + self._xvel) / 2) * dt) / self._radscale
            dy = (((_yvel + self._yvel) / 2) * dt) / self._radscale

            self._xvel = _xvel
            self._yvel = _yvel

            self._dx += dx * self._xscale
            self._dy += dy * self._yscale

            _genevt()

        return math.sqrt((dx**2) + (dy**2))

    def scrollEvent(self, dx=0, dy=0, free=False):
        """
        Generate scroll events from parameters and displacement

        @param int dx           delta movement from last call on x-axis
        @param int dy           delta movement from last call on y-axis
        @param bool free        set to true for free ball move

        @return float           absolute distance moved this tick
        """
        # Compute time step
        _tmp = time.monotonic()
        dt = _tmp - self._scr_lastTime
        self._scr_lastTime = _tmp

        def _genevt():
            _syn = False
            if int(self._scr_dx):
                self.relEvent(rel=Rels.REL_HWHEEL, val=int(math.copysign(1, self._scr_dx)))
                self._scr_dx -= int(self._scr_dx)
                _syn = True
            if int(self._scr_dy):
                self.relEvent(rel=Rels.REL_WHEEL, val=int(math.copysign(1, self._scr_dy)))
                self._scr_dy -= int(self._scr_dy)
                _syn = True
            if _syn:
                self.synEvent()
            return _syn

        if not free:
            # Compute mouse movement from integer part of d * scale
            self._scr_dx += dx * self._scr_xscale
            self._scr_dy += dy * self._scr_yscale

            _nev = _genevt()

            # Compute instant velocity
            try:
                self._scr_xvel = sum(self._scr_xvel_dq) / len(self._scr_xvel_dq)
                self._scr_yvel = sum(self._scr_yvel_dq) / len(self._scr_yvel_dq)
            except ZeroDivisionError:
                self._scr_xvel = 0.0
                self._scr_yvel = 0.0

            if dt > 0:
                self._scr_xvel_dq.append(dx * self._scr_radscale / dt)
                self._scr_yvel_dq.append(dy * self._scr_radscale / dt)

        else:
            # Free movement update velocity and compute movement
            self._scr_xvel_dq.clear()
            self._scr_yvel_dq.clear()

            _hyp = math.sqrt((self._scr_xvel**2) + (self._scr_yvel**2))
            if _hyp:
                _ax = self._scr_a * (abs(self._scr_xvel) / _hyp)
                _ay = self._scr_a * (abs(self._scr_yvel) / _hyp)
            else:
                _ax = self._scr_a
                _ay = self._scr_a

            # Cap friction deceleration
            _dvx = min(abs(self._scr_xvel), _ax * dt)
            _dvy = min(abs(self._scr_yvel), _ay * dt)

            # Compute new velocity
            _xvel = self._scr_xvel - math.copysign(_dvx, self._scr_xvel)
            _yvel = self._scr_yvel - math.copysign(_dvy, self._scr_yvel)

            # Compute displacement
            dx = (((_xvel + self._scr_xvel) / 2) * dt) / self._scr_radscale
            dy = (((_yvel + self._scr_yvel) / 2) * dt) / self._scr_radscale

            self._scr_xvel = _xvel
            self._scr_yvel = _yvel

            self._scr_dx += dx * self._scr_xscale
            self._scr_dy += dy * self._scr_yscale

            _nev = _genevt()

        return _nev


class Keyboard(UInput):
    """
    Keyboard uinput class, create a keyboard device.

    keyEvent queues key presses and releases, synEvent generates them with
    their scan codes.

    auto-repeat delay and period are preset respectively to 250ms and 33ms
    setDelayPeriod permits to update these values
    """

    def __init__(self):
        super().__init__(
            vendor=0x28DE,
            product=0x1142,
            version=1,
            name=b"Steam Controller Keyboard",
            keys=scans.keys(),
            axes=[],
            rels=[],
            keyboard=True,
        )
        self._delay = 250
        self._period = 33
        self._pressed = set()
        self._to_press = []
        self._to_release = []

    def createDevice(self):
        super().createDevice()
        super().setDelayPeriod(self._delay, self._period)

    def setDelayPeriod(self, delay, period):
        """
        Update auto-repeat delay and period, applied when the device is created

        @param int delay        delay in ms
        @param int period       period is ms
        """
        self._delay = delay
        self._period = period
        if self.created():
            super().setDelayPeriod(delay, period)

    def keyEvent(self, key, val):
        """
        Queue up key presses and releases to be handled in syn callback

        @param int key          key or btn event (KEY_* or BTN_*)
        @param int val          event value
        """
        if val:
            self._to_press.append(key)
        else:
            self._to_release.append(key)

    def _pressEvent(self, keys):
        """
        Generate key press event with corresponding scan codes.
        Events are generated only for new keys.

        @param list of Keys keys        keys to press
        """
        new = [k for k in keys if k not in self._pressed]
        for i in new:
            self.scanEvent(scans[i])
            super().keyEvent(i, 1)
        if new:
            super().synEvent()
            self._pressed |= set(new)

    def _releaseEvent(self, keys=None):
        """
        Generate key release event with corresponding scan codes.
        Events are generated only for keys that was pressed

        @param list of Keys keys        keys to release, give None or empty list
                                        to release all
        """
        rem = [k for k in keys if k in self._pressed] if keys else list(self._pressed)
        for i in rem:
            self.scanEvent(scans[i])
            super().keyEvent(i, 0)
        if rem:
            super().synEvent()
            self._pressed -= set(rem)

    def synEvent(self):
        if self._to_press:
            self._pressEvent(self._to_press)
        if self._to_release:
            self._releaseEvent(self._to_release)
        self._to_press = []
        self._to_release = []
