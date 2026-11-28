
import logging
import time

from gpiozero import OutputDevice, InputDevice


class Microswitch:
    def __init__(self, pindict, name):
        self.name = name
        self.pindict = pindict
        self.switch_state = InputDevice(self.pindict["switch_state"], pull_up=False)
        self.switch_power = OutputDevice(self.pindict["switch_power"])

    def get_state(self):
        return self.switch_state.value



if __name__ == '__main__':
    logging.basicConfig(level=logging.DEBUG)
    print("Microswitch Test")
    pindict = {
        "switch_state": 12,
        "switch_power": 1
    }
    switch = Microswitch(pindict, "")
    while True:
        print("Switch state: ", switch.get_state())
        time.sleep(1)