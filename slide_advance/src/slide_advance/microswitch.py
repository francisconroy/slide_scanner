
import logging
import time

from gpiozero import OutputDevice, Button


class Microswitch:
    def __init__(self, pindict, name):
        self.name = name
        self.pindict = pindict
        self.switch_state = Button(self.pindict["switch_state"], pull_up=True)
        self.switch_power = OutputDevice(self.pindict["switch_power"])
        self.switch_power.on()

    def is_pressed(self) -> bool:
        return not self.switch_state.is_active



if __name__ == '__main__':
    logging.basicConfig(level=logging.DEBUG)
    print("Microswitch Test")
    pindict = {
        "switch_state": 12,
        "switch_power": 1
    }
    switch = Microswitch(pindict, "")
    prev_state = switch.get_state()
    while True:
        next_state = switch.get_state()
        if next_state != prev_state:
            prev_state = next_state
            print("Switch state: ", switch.get_state())
        time.sleep(0.001)