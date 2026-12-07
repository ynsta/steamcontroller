"""SteamController USB logic tested with fake libusb objects."""

import usb1

import steamcontroller as scm
from steamcontroller import EXITCMD, SCI_NULL, WIRED_PID, WIRELESS_PID, SteamController


class FakeSetting:
    def __init__(self, number, subclass=0, protocol=0):
        self.number, self.subclass, self.protocol = number, subclass, protocol

    def getNumber(self):
        return self.number

    def getClass(self):
        return 3

    def getSubClass(self):
        return self.subclass

    def getProtocol(self):
        return self.protocol


class FakeTransfer:
    def __init__(self):
        self.submitted = False

    def setInterrupt(self, endpoint, length, callback):
        self.endpoint = endpoint

    def submit(self):
        self.submitted = True

    def isSubmitted(self):
        return self.submitted


class FakeHandle:
    """USB handle of a device exposing HID interfaces (keyboard, mouse, controllers)."""

    def __init__(self, pid, busy=()):
        if pid == WIRED_PID:
            settings = [FakeSetting(0, 1, 1), FakeSetting(1, 1, 2), FakeSetting(2)]
        else:
            settings = [FakeSetting(0, 1, 1)] + [FakeSetting(n) for n in range(1, 5)]
        self.config = [[s] for s in settings]
        self.busy = set(busy)
        self.claimed = []
        self.detached = []
        self.writes = []
        self.closed = self.reset = False

    def getDevice(self):
        return [self.config]

    def kernelDriverActive(self, number):
        return number not in self.detached

    def detachKernelDriver(self, number):
        self.detached.append(number)

    def claimInterface(self, number):
        if number in self.busy:
            raise usb1.USBErrorBusy(usb1.libusb1.LIBUSB_ERROR_BUSY)
        self.claimed.append(number)

    def releaseInterface(self, number):
        self.claimed.remove(number)

    def resetDevice(self):
        self.reset = True

    def close(self):
        self.closed = True

    def getTransfer(self):
        return FakeTransfer()

    def controlWrite(self, request_type, request, value, index, data, timeout):
        self.writes.append((index, bytes(data)))


class FakeContext:
    def __init__(self, devices):
        self.devices = devices  # pid -> list of handles returned in order
        self.timeouts = []

    def openByVendorIDAndProductID(self, vendor, pid, skip_on_error):
        handles = self.devices.get(pid)
        return handles.pop(0) if handles else None

    def handleEvents(self):
        pass

    def handleEventsTimeout(self, tv=0):
        self.timeouts.append(tv)


def make_controller(devices, callback=lambda *_: None, keep_alive=False):
    sc = SteamController.__new__(SteamController)  # skip the real USB context
    sc._handle = None
    sc._replay = False
    sc._cb = callback
    sc._cb_args = None
    sc._cmsg = scm.deque()
    sc._ctx = FakeContext(devices)
    sc._transfer_list = []
    sc.keep_alive = keep_alive
    return sc


def test_wired_claims_interface_matching_control_index():
    handle = FakeHandle(WIRED_PID)
    sc = make_controller({WIRED_PID: [handle]})

    sc._open()

    assert handle.claimed == [2]
    assert sc._ccidx == 2
    assert handle.detached == [0, 1, 2]  # keyboard and mouse emulation detached


def test_dongle_takes_first_free_slot_and_closes_other_handles():
    handles = [FakeHandle(WIRELESS_PID, busy={1}) for _ in range(4)]
    sc = make_controller({WIRELESS_PID: list(handles)})

    sc._open()

    assert sc._handle is handles[1]
    assert handles[1].claimed == [2]
    assert [h.closed for h in handles] == [True, False, True, True]


def test_all_busy_leaves_no_handle():
    handles = [FakeHandle(WIRELESS_PID, busy={1, 2, 3, 4}) for _ in range(4)]
    sc = make_controller({WIRELESS_PID: list(handles)})

    try:
        sc._open()
    except ValueError as err:
        assert 'busy' in str(err)
    else:
        raise AssertionError('ValueError expected')

    assert sc._handle is None
    assert all(h.closed for h in handles)
    sc._close()  # nothing to close, must not send EXITCMD to a busy controller
    assert all(h.writes == [] for h in handles)


def test_close_does_not_reset_the_dongle():
    handle = FakeHandle(WIRELESS_PID)
    sc = make_controller({WIRELESS_PID: [handle]})
    sc._open()

    sc._close()

    assert handle.writes[-1] == (1, EXITCMD.ljust(64, b'\x00'))
    assert handle.claimed == []
    assert handle.closed and not handle.reset


def test_wired_replays_last_input_from_main_loop(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(scm, 'monotonic', lambda: now[0])
    calls = []
    sc = make_controller({WIRED_PID: [FakeHandle(WIRED_PID)]}, lambda _sc, sci: calls.append(sci))
    sc._open()
    sc._tup = SCI_NULL
    sc._callback()  # an input was received: fast period

    now[0] += scm.LPERIOD
    sc._poll()
    assert len(calls) == 2
    for _ in range(3):
        now[0] += scm.HPERIOD * 1.5
        sc._poll()
    assert len(calls) == 5
    assert all(timeout >= 0 for timeout in sc._ctx.timeouts)

    now[0] += scm.DURATION + 1  # idle: back to the slow period
    sc._poll()
    assert sc._period == scm.LPERIOD


def test_run_sends_queued_messages_then_exits():
    handle = FakeHandle(WIRELESS_PID)
    sc = make_controller({WIRELESS_PID: [handle]})
    sc._open()
    sc.addFeedback(0, amplitude=1)
    sc.addFeedback(1, amplitude=2)
    sc.addExit()

    sc.run()

    data = [d for _, d in handle.writes[2:]]
    assert [d[:3] for d in data[:2]] == [b'\x8f\x07\x00', b'\x8f\x07\x01']
    assert data[2] == EXITCMD.ljust(64, b'\x00')
    assert handle.closed


def test_control_messages_are_fifo():
    sc = make_controller({})
    sc.addFeedback(0, amplitude=1)
    sc.addExit()
    assert sc._cmsg.pop()[:3] == b'\x8f\x07\x00'
    assert sc._cmsg.pop() == EXITCMD
