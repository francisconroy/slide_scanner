import argparse
import enum
import logging

from .microswitch import Microswitch
from .stepper_driver import StepperMotorTB6560, Direction
from .webserver import AdvanceStepLimitExceeded, run_webserver


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the slide advance webserver.")
    parser.add_argument(
        "--max-steps", type=int, default=220,
        help="maximum motor steps before the next switch activation (default: %(default)s)",
    )
    args = parser.parse_args()
    if args.max_steps < 1:
        parser.error("--max-steps must be positive")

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
    DIRECTION = Direction.CCW

    def on_advance() -> None:
        class State(enum.Enum):
            on_switch = enum.auto()
            waiting_for_switch = enum.auto()
            trimming = enum.auto()
            done = enum.auto()

        FINAL_TRIM_STEPS = 0

        steps = 0
        state = State.on_switch if switch.is_pressed() else State.waiting_for_switch
        while state != State.done:
            if state == State.on_switch:
                motor.step(DIRECTION)
                steps += 1
                if not switch.is_pressed():
                    state = State.waiting_for_switch
            elif state == State.waiting_for_switch:
                motor.step(DIRECTION)
                steps += 1
                if switch.is_pressed():
                    state = State.trimming
            elif state == State.trimming:
                for _ in range(FINAL_TRIM_STEPS):
                    motor.step(DIRECTION)
                steps += FINAL_TRIM_STEPS
                state = State.done

            if state in (State.on_switch, State.waiting_for_switch) and steps >= args.max_steps:
                raise AdvanceStepLimitExceeded(
                    f"No new microswitch activation within {args.max_steps} motor steps"
                )

    run_webserver(on_advance=on_advance, port=8080)


if __name__ == "__main__":
    main()
