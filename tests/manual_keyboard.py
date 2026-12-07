"""Manual check: press Enter to alternately press and release Q (needs /dev/uinput access)."""

from steamcontroller.uinput import Keyboard, Keys

keyboard = Keyboard()
pressed = False
try:
    while True:
        input()
        pressed = not pressed
        keyboard.keyEvent(Keys.KEY_Q, int(pressed))
        keyboard.synEvent()
except (KeyboardInterrupt, EOFError):
    pass
