"""Manual check of the trackball inertia model (needs /dev/uinput access)."""

import time

from steamcontroller.uinput import Mouse


def throw_and_roll(mouse, direction):
    # move 65536 in 1/4 sec
    for _ in range(250):
        d = mouse.moveEvent(direction * 65536.0 / 250.0, 0)
        time.sleep(0.001)

    # let the ball roll
    t0 = time.time()
    dtotal = 0
    while d != 0.0:
        d = mouse.moveEvent(0, 0, True)
        dtotal += d
    print(f'Inertia time = {time.time() - t0:f}, total mvmt = {int(dtotal):d}')


mouse = Mouse()
throw_and_roll(mouse, 1)
for friction in (4.0, 10.0):
    print(f'Set friction to {friction}')
    mouse.updateParams(friction=friction)
    throw_and_roll(mouse, -1 if friction == 4.0 else 1)
