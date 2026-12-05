import logging

from .microswitch import Microswitch
from .stepper_driver import StepperMotorTB6560, Direction
from .webserver import run_webserver


def main() -> None:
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

    def on_advance() -> None:
        while not switch.is_pressed():
            motor.step(Direction.CCW)

    run_webserver(on_advance=on_advance, port=8080)


if __name__ == "__main__":
    main()

