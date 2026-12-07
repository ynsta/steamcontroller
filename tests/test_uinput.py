"""libuinput ctypes binding tests: events are written to a pipe instead of /dev/uinput."""

import os
import struct

import pytest

import steamcontroller.uinput as sui

# struct input_event on 64 bits Linux: struct timeval, __u16 type, __u16 code, __s32 value
INPUT_EVENT = struct.Struct('llHHi')
EV_SYN, EV_KEY, EV_REL, EV_ABS, EV_MSC = 0x00, 0x01, 0x02, 0x03, 0x04


@pytest.fixture(params=[sui.Gamepad])
def piped_device(request):
    read_fd, write_fd = os.pipe()
    dev = request.param()
    dev._fd = write_fd

    def events():
        data = os.read(read_fd, 4096)
        return [ev[2:] for ev in INPUT_EVENT.iter_unpack(data)]

    yield dev, events
    dev._fd = None
    os.close(read_fd)
    os.close(write_fd)


def test_events_are_encoded(piped_device):
    dev, events = piped_device

    dev.keyEvent(sui.Keys.BTN_A, 1)
    dev.axisEvent(sui.Axes.ABS_X, -32768)
    dev.relEvent(sui.Rels.REL_WHEEL, -1)
    dev.scanEvent(0x70004)
    dev.synEvent()

    assert events() == [
        (EV_KEY, sui.Keys.BTN_A, 1),
        (EV_ABS, sui.Axes.ABS_X, -32768),
        (EV_REL, sui.Rels.REL_WHEEL, -1),
        (EV_MSC, 4, 0x70004),
        (EV_SYN, 0, 0),
    ]


def test_create_device_failure_raises(monkeypatch):
    class FailingLib:
        def uinput_init(self, *args):
            return -1

        def uinput_syn(self, fd):
            raise AssertionError('must not write without a device')

    dev = sui.Gamepad()
    monkeypatch.setattr(dev, '_lib', FailingLib())
    with pytest.raises(OSError, match='open /dev/uinput'):
        dev.synEvent()
    assert dev._fd is None


def test_managed_events():
    dev = sui.Gamepad()
    assert dev.keyManaged(sui.Keys.BTN_A)
    assert not dev.keyManaged(sui.Keys.KEY_A)
    assert dev.axisManaged(sui.Axes.ABS_HAT0X)
    assert not dev.relManaged(sui.Rels.REL_X)


def test_scroll_friction_is_used():
    mouse = sui.Mouse()
    default = mouse._scr_a
    mouse.updateScrollParams(friction=100.0)
    assert mouse._scr_a == pytest.approx(default * 100.0 / sui.Mouse.DEFAULT_SCR_FRICTION)
    # default scroll deceleration matches the mouse one, as before the fix
    assert default == pytest.approx(mouse._acc)


@pytest.mark.parametrize('piped_device', [sui.Keyboard], indirect=True)
def test_keyboard_emits_key_events_with_scan_codes(piped_device):
    dev, events = piped_device

    dev.keyEvent(sui.Keys.KEY_A, 1)
    dev.synEvent()
    dev.keyEvent(sui.Keys.KEY_A, 0)
    dev.synEvent()

    assert events() == [
        (EV_MSC, 4, sui.scans[sui.Keys.KEY_A]),
        (EV_KEY, sui.Keys.KEY_A, 1),
        (EV_SYN, 0, 0),
        (EV_MSC, 4, sui.scans[sui.Keys.KEY_A]),
        (EV_KEY, sui.Keys.KEY_A, 0),
        (EV_SYN, 0, 0),
    ]


def test_keyboard_is_created_lazily_with_repeat_settings(monkeypatch):
    calls = []

    class FakeLib:
        def uinput_init(self, *args):
            calls.append('init')
            return 42

        def uinput_set_delay_period(self, fd, delay, period):
            calls.append(('rep', fd, delay, period))

        def uinput_syn(self, fd):
            calls.append('syn')

    keyboard = sui.Keyboard()
    assert not keyboard.created()
    keyboard._lib = FakeLib()
    keyboard.setDelayPeriod(300, 40)
    assert calls == []

    super(sui.Keyboard, keyboard).synEvent()

    assert calls == ['init', ('rep', 42, 300, 40), 'syn']
    keyboard._fd = None
