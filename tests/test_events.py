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
    monkeypatch.setattr(events, 'monotonic', lambda: now[0])
    evm = EventMapper(uinput_devices=(gamepad,))
    evm.setStickAxes(sui.Axes.ABS_X, sui.Axes.ABS_Y)
    sc = FakeController()

    evm.process(sc, sci(buttons=SCButtons.STEAM))
    assert not sc.exit
    now[0] += events.EXIT_PRESS_DURATION + 0.1
    evm.process(sc, sci(buttons=SCButtons.STEAM, lpad_x=1000))

    assert sc.exit
    # devices are destroyed and no event is generated after (it would create them again)
    assert gamepad.events[-1] == ('destroy',)


def test_unmanaged_key_raises(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    with pytest.raises(RuntimeError, match='no uinput_device'):
        evm.setButtonAction(SCButtons.A, sui.Keys.KEY_ENTER)


def test_pad_click_callback_receives_pad_and_does_not_crash(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    calls = []
    evm.setPadButtonCallback(
        Pos.RIGHT, lambda _evm, pad, pressed: calls.append((pad, pressed)), clicked=True
    )
    clicked = SCButtons.RPAD | SCButtons.RPADTOUCH

    evm.process(FakeController(), sci(buttons=clicked, rpad_x=100))
    evm.process(FakeController(), sci(buttons=0))

    assert calls == [(Pos.RIGHT, True), (Pos.RIGHT, False)]


def test_pad_touch_callback_with_axes_buttons(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    touches = []
    evm.setPadAxesAsButtons(Pos.LEFT, [sui.Axes.ABS_HAT0X, sui.Axes.ABS_HAT0Y])
    evm.setPadButtonCallback(Pos.LEFT, lambda _evm, pad, x, y: touches.append(pad))

    evm.process(FakeController(), sci(buttons=SCButtons.LPADTOUCH, lpad_x=0, lpad_y=30000))

    assert touches == [Pos.LEFT]
    assert ('abs', sui.Axes.ABS_HAT0Y, -1) in gamepad.events  # axes still active


def test_trigger_button_press_and_release(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    evm.setTrigButton(Pos.LEFT, sui.Keys.BTN_A)
    sc = FakeController()

    for value in (0, 30, 80, 150, 255, 255, 100, 0):
        evm.process(sc, sci(ltrig=value))

    keys = [ev for ev in gamepad.events if ev[0] == 'key']
    assert keys == [('key', sui.Keys.BTN_A, 1), ('key', sui.Keys.BTN_A, 0)]


def test_stick_buttons_diagonal_and_slow_push():
    keyboard = FakeDevice(
        keys=[sui.Keys.KEY_UP, sui.Keys.KEY_LEFT, sui.Keys.KEY_DOWN, sui.Keys.KEY_RIGHT]
    )
    evm = EventMapper(uinput_devices=(keyboard,))
    evm.setStickButtons([sui.Keys.KEY_UP, sui.Keys.KEY_LEFT, sui.Keys.KEY_DOWN, sui.Keys.KEY_RIGHT])
    sc = FakeController()

    # slow push toward top-right, 1000 per packet, up to the 23170 diagonal
    for value in range(0, 23171, 1000):
        evm.process(sc, sci(lpad_x=value, lpad_y=value))
    evm.process(sc, sci(lpad_x=0, lpad_y=0))

    assert [ev for ev in keyboard.events if ev[0] == 'key'] == [
        ('key', sui.Keys.KEY_UP, 1),
        ('key', sui.Keys.KEY_RIGHT, 1),
        ('key', sui.Keys.KEY_UP, 0),
        ('key', sui.Keys.KEY_RIGHT, 0),
    ]


def test_stick_pressed_callback_called_once_per_press(gamepad):
    evm = EventMapper(uinput_devices=(gamepad,))
    calls = []
    evm.setStickPressedCallback(lambda _evm: calls.append(1))

    for _ in range(3):
        evm.process(FakeController(), sci(buttons=SCButtons.LPAD))

    assert calls == [1]


def test_release_all(gamepad):
    gamepad._fd = 1  # pretend the device exists
    evm = EventMapper(uinput_devices=(gamepad,))
    evm.setButtonAction(SCButtons.A, sui.Keys.BTN_A)
    evm.process(FakeController(), sci(buttons=SCButtons.A))
    gamepad.events.clear()

    evm.releaseAll()
    gamepad._fd = None

    assert ('key', sui.Keys.BTN_A, 0) in gamepad.events
    assert ('abs', sui.Axes.ABS_X, 0) in gamepad.events
    assert gamepad.events[-1] == ('syn',)
    # the next press is generated again
    evm.process(FakeController(), sci(buttons=0))
    evm.process(FakeController(), sci(buttons=SCButtons.A))
    assert gamepad.events[-2] == ('key', sui.Keys.BTN_A, 1)
