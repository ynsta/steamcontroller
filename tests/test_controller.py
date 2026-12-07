"""SteamController internals that do not need USB hardware."""

import threading
import time

import steamcontroller as scm
from steamcontroller import EXITCMD, SCI_NULL, SteamController


def make_controller(callback):
    sc = SteamController.__new__(SteamController)  # skip USB initialisation
    sc._handle = None
    sc._timer = None
    sc._timer_stop = threading.Event()
    sc._cb = callback
    sc._cb_args = None
    sc._cmsg = scm.deque()
    sc._tup = SCI_NULL
    sc._period = 0.01
    sc._lastusb = time.time() - 1.0
    return sc


def test_timer_replays_last_input_until_stopped(monkeypatch):
    monkeypatch.setattr(scm, 'HPERIOD', 0.001)
    monkeypatch.setattr(scm, 'DURATION', 1e9)
    calls = []
    sc = make_controller(lambda _sc, sci: calls.append(sci))

    sc._start_timer()
    time.sleep(0.1)
    sc._stop_timer()
    count = len(calls)
    time.sleep(0.05)

    assert count > 3
    assert len(calls) == count
    assert threading.active_count() == 1


def test_restart_timer_keeps_single_thread():
    sc = make_controller(lambda *_: None)
    for _ in range(5):
        sc._start_timer()
    sc._stop_timer()
    time.sleep(0.05)
    assert threading.active_count() == 1


def test_control_messages_are_fifo():
    sc = make_controller(lambda *_: None)
    sc.addFeedback(0, amplitude=1)
    sc.addExit()
    assert sc._cmsg.pop()[:3] == b'\x8f\x07\x00'
    assert sc._cmsg.pop() == EXITCMD
