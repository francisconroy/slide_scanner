import logging
import time

from .stepper_driver import StepperMotorTB6560, Direction

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    print("Slide Advance")
    pindict = {
        "dirpin": 16,
        "steppin": 21,
        "sleeppin": 20
    }
    motor = StepperMotorTB6560(pindict, "")
    motor.step(Direction.CW)
    motor.multistep(100)
    time.sleep(1)
    motor.multistep(-100)