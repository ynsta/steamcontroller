# The MIT License (MIT)
#
# Copyright (c) 2015 Paul Wachendorf <paul.wachendorf@web.de>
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

"""Steam Controller Callback Mode example"""

import sys

from steamcontroller import SCButtons, SteamController
from steamcontroller.events import EventMapper, Pos


def button_pressed_callback(evm, btn, pressed):
    print(f"Button {btn} was {'pressed' if pressed else 'released'}.")

    if btn == SCButtons.STEAM and not pressed:
        print("pressing the STEAM button terminates the program")
        sys.exit()


def touchpad_click_callback(evm, pad, pressed):
    print(f"Touchpad {pad} was {'pressed' if pressed else 'released'}")


def touchpad_touch_callback(evm, pad, x, y):
    print(f"Touchpad {pad} was touched @{x},{y}")


def stick_pressed_callback(evm):
    print("Stick pressed")


def stick_axes_callback(evm, x, y):
    print(f"Stick Position is {x}, {y}")


def trigger_axes_callback(evm, pos, value):
    print(f"Trigger axes {pos} has value {value}")


def evminit():
    evm = EventMapper(uinput_devices=())  # callbacks only, no virtual device
    for btn in (
        SCButtons.STEAM,
        SCButtons.A,
        SCButtons.B,
        SCButtons.X,
        SCButtons.Y,
        SCButtons.LB,
        SCButtons.RB,
        SCButtons.LT,
        SCButtons.RT,
        SCButtons.LGRIP,
        SCButtons.RGRIP,
        SCButtons.START,
        SCButtons.BACK,
    ):
        evm.setButtonCallback(btn, button_pressed_callback)
    evm.setPadButtonCallback(Pos.LEFT, touchpad_touch_callback)
    evm.setPadButtonCallback(Pos.RIGHT, touchpad_click_callback, clicked=True)
    evm.setStickAxesCallback(stick_axes_callback)
    evm.setStickPressedCallback(stick_pressed_callback)
    evm.setTrigAxesCallback(Pos.RIGHT, trigger_axes_callback)
    evm.setTrigAxesCallback(Pos.LEFT, trigger_axes_callback)
    return evm


def main():
    evm = evminit()
    sc = SteamController(callback=evm.process)
    sc.run()


if __name__ == '__main__':
    main()
