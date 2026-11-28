import logging
import time

from .microswitch import Microswitch
from .stepper_driver import StepperMotorTB6560, Direction

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    print("Slide Advance")
    pindict = {
        "dirpin": 20,
        "steppin": 21,
        "sleeppin": 16,
        "switch_state": 12,
        "switch_power": 1
    }
    motor = StepperMotorTB6560(pindict, "")
    switch = Microswitch(pindict, "")

    while switch.get_state() == False:
        motor.step(Direction.CW)