import logging
import time

from .stepper_driver import StepperMotorTB6560, Direction

if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    print("Slide Advance")
    pindict = {
        "dirpin": 20,
        "steppin": 21,
        "sleeppin": 16
    }
    motor = StepperMotorTB6560(pindict, "")
    motor.step(Direction.CW)
    motor.multistep(200)
    time.sleep(1)
    motor.multistep(-200)