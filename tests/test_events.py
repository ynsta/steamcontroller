"""EventMapper behavior tests using fake uinput devices (no hardware needed)."""

import pytest

import steamcontroller.uinput as sui
from steamcontroller import SCI_NULL, SCButtons, SCStatus
from steamcontroller.events import EventMapper, Pos


class FakeDevice(sui.UInput):
    """UInput that records events instead of writing to /dev/uinput."""

    def __init__(self, keys=(), axes=(), rels=()):
        super().__init__(
            vendor=0,
            product=0,
            version=0,
            name=b'fake',
            keys=list(keys),
            axes=list(axes),
            rels=list(rels),
        )
        self.events = []

    def keyEvent(self, key, val):
        self.events.append(('key', key, val))

    def axisEvent(self, axis, val):
        self.events.append(('abs', axis, val))

    def relEvent(self, rel, val):
        self.events.append(('rel', rel, val))

    def synEvent(self):
        self.events.append(('syn',))

    def destroyDevice(self):
        self.events.append(('destroy',))


class FakeController:
    def __init__(self):
        self.feedbacks = []
        self.exit = False

    def addFeedback(self, position, amplitude=128, period=0, count=1):
        self.feedbacks.append((position, amplitude))

    def addExit(self):
        self.exit = True


def sci(**fields):
    return SCI_NULL._replace(status=SCStatus.INPUT, **fields)


@pytest.fixture
def gamepad():
    return FakeDevice(
        keys=[sui.Keys.BTN_A, sui.Keys.BTN_B],
        axes=[
            (sui.Axes.ABS_X, -32768, 32767, 0, 0),
            (sui.Axes.ABS_Y, -32768, 32767, 0, 0),
            (sui.Axes.ABS_Z, 0, 255, 0, 0),
            (sui.Axes.ABS_HAT0X, -1, 1, 0, 0),
            (sui.Axes.ABS_HAT0Y, -1, 1, 0, 0),
        ],
    )


def test_button_action_press_and_release(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    evm.setButtonAction(SCButtons.A, sui.Keys.BTN_A)
    sc = FakeController()

    evm.process(sc, sci(buttons=SCButtons.A))
    evm.process(sc, sci(buttons=0))

    assert gamepad.events == [
        ('key', sui.Keys.BTN_A, 1),
        ('syn',),
        ('key', sui.Keys.BTN_A, 0),
        ('syn',),
    ]


def test_non_input_status_is_ignored(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    evm.setButtonAction(SCButtons.A, sui.Keys.BTN_A)

    evm.process(FakeController(), SCI_NULL._replace(status=SCStatus.IDLE, buttons=SCButtons.A))

    assert gamepad.events == []


def test_button_callback_is_called(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    calls = []
    evm.setButtonCallback(SCButtons.B, lambda _evm, btn, pressed: calls.append((btn, pressed)))

    evm.process(FakeController(), sci(buttons=SCButtons.B))
    evm.process(FakeController(), sci(buttons=0))

    assert calls == [(SCButtons.B, True), (SCButtons.B, False)]


def test_trigger_axis(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    evm.setTrigAxis(Pos.LEFT, sui.Axes.ABS_Z)

    evm.process(FakeController(), sci(ltrig=120))
    evm.process(FakeController(), sci(ltrig=120))

    assert gamepad.events == [('abs', sui.Axes.ABS_Z, 120), ('syn',)]


def test_stick_axes_reverted_y(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    evm.setStickAxes(sui.Axes.ABS_X, sui.Axes.ABS_Y)

    evm.process(FakeController(), sci(lpad_x=1000, lpad_y=2000))

    assert gamepad.events == [
        ('abs', sui.Axes.ABS_X, 1000),
        ('abs', sui.Axes.ABS_Y, -2000),
        ('syn',),
    ]


def test_pad_axes_as_buttons_hat(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    evm.setPadAxesAsButtons(Pos.LEFT, [sui.Axes.ABS_HAT0X, sui.Axes.ABS_HAT0Y], deadzone=0.3)
    sc = FakeController()

    evm.process(sc, sci(buttons=SCButtons.LPADTOUCH, lpad_x=0, lpad_y=30000))
    evm.process(sc, sci(buttons=0))

    assert ('abs', sui.Axes.ABS_HAT0Y, -1) in gamepad.events
    assert gamepad.events[-2:] == [('abs', sui.Axes.ABS_HAT0Y, 0), ('syn',)]
    assert sc.feedbacks  # touch mode gives haptic feedback


def test_pad_touch_callbacks_are_per_pad(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    left, right = [], []
    evm.setPadButtonCallback(Pos.LEFT, lambda _evm, pad, x, y: left.append(pad))
    evm.setPadButtonCallback(Pos.RIGHT, lambda _evm, pad, x, y: right.append(pad))

    evm.process(FakeController(), sci(buttons=SCButtons.RPADTOUCH, rpad_x=100, rpad_y=100))

    assert left == []
    assert right == [Pos.RIGHT]


def test_long_steam_press_exits(gamepad, monkeypatch):
    import steamcontroller.events as events

    now = [100.0]
    monkeypatch.setattr(events, 'time', lambda: now[0])
    evm = EventMapper(uinput_devices=(gamepad,))
    sc = FakeController()

    evm.process(sc, sci(buttons=SCButtons.STEAM))
    assert not sc.exit
    now[0] += events.EXIT_PRESS_DURATION + 0.1
    evm.process(sc, sci(buttons=SCButtons.STEAM))

    assert sc.exit
    assert ('destroy',) in gamepad.events


def test_unmanaged_key_raises(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    with pytest.raises(RuntimeError, match='no uinput_device'):
        evm.setButtonAction(SCButtons.A, sui.Keys.KEY_ENTER)
