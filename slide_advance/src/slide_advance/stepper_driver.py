# the file 'currentpos.txt' should be in the working directory and will be accessed
# every time the system starts. This way the printer can keep a record of it's current position.
import enum
import logging
import time

from gpiozero import OutputDevice


LOGGER = logging.getLogger(__name__)

class Direction(enum.IntEnum):
    CW = 1
    CCW = 2

## Generic stepper motor driver class
# @ brief Generic class for each driver type
class StepperMotor:
    delay = 0.001
    # init is generic
    def __init__(self, pindict, name):
        self.name = name
        self.pindict = pindict
        self.sleep = True
        self.pins = {}
        LOGGER.info("configuring GPIO")
        self.pin_init()

    # user to implement
    def pin_init(self):
        pass

    # User to implement
    # @brief Function which allows the driver to make a single step in the given direction
    # @param direction direction as a string either 'CW' or 'CCW'
    # In general this function must be implemented for each motor driver instance
    def step(self, direction: Direction):
        pass

    # user to implement
    def sleepmode(self, state):
        pass

    def gotoposition(self, desired_position):
        # calculate offset
        movement = desired_position - self.current_position
        self.multistep(movement)

    def multistep(self, steps_to_do):
        if steps_to_do < 0:
            direction = Direction.CCW
        else:
            direction = Direction.CW
        steps = abs(steps_to_do)

        if steps != 0:
            self.sleepmode(False) # Take the driver out of sleep
            for single_step in range(steps):
                self.step(direction)
            self.sleepmode(True) # put the driver back to sleep

class StepperMotorA4988(StepperMotor):
    delay = 0.001
    type = "A4988"

    def pin_init(self):
        self.reqpins = ['dirpin',
                        'steppin',
                        'sleeppin',
                        'resetpin',
                        'ms3pin',
                        'ms2pin',
                        'ms1pin',
                        'enpin']

        # set all pins as outputs
        for pinname in self.reqpins:
            LOGGER.info(self.pindict[pinname])
            self.pins[pinname] = OutputDevice(
                self.pindict[pinname], active_high=True, initial_value=False
            )

        # configure multistepping
        mspinnames = ['ms3pin', 'ms2pin', 'ms1pin']
        for pinname in mspinnames:
            self.pins[pinname].off()

        time.sleep(0.001)  # 1ms delay
        #take driver out of sleep
        self.pins['sleeppin'].on()
        self.pins['resetpin'].on()


        self.sleepmode(False)

    def step(self, direction):
        self.sleepmode(False)
        if direction == Direction.CW:
            self.pins['dirpin'].on()
        elif direction == Direction.CCW:
            self.pins['dirpin'].off()
        else:
            raise ValueError("Direction is not valid %s", direction)
        time.sleep(StepperMotorA4988.delay)  # sleep 5us
        self.pins['steppin'].on()
        time.sleep(StepperMotorA4988.delay)  # sleep 5us
        self.pins['steppin'].off()

    def sleepmode(self, state):
        if state:
            self.pins['sleeppin'].off()
            time.sleep(0.002)  # 2ms delay
        else:
            self.pins['sleeppin'].on()
            time.sleep(0.002)  # 2ms delay


class StepperMotorTB6560(StepperMotor):
    delay = 0.001
    type = "TB6560"

    def pin_init(self):
        self.reqpins = ['steppin',  # does one step on the driver when you enable it
                        'dirpin',  # change direction of stepping (CW or CCW)
                        'sleeppin']  # takes driver out of sleep
        # set all pins as outputs
        for pinname in self.reqpins:
            LOGGER.info(self.pindict[pinname])
            pinnumber = self.pindict[pinname]
            self.pins[pinname] = OutputDevice(
                pinnumber, active_high=True, initial_value=False
            )
        time.sleep(0.001)  # 1ms delay

        # take driver out of sleep
        if self.pindict['sleeppin'] is not None:
            self.pins['sleeppin'].off()
            self.pins['steppin'].on()
            time.sleep(0.002)  # 2ms delay

    def step(self, direction: Direction):
        LOGGER.debug("StepperMotorTB6560.step() called with direction %s", direction)
        self.sleepmode(False)
        if direction == Direction.CW:
            self.pins['dirpin'].on()
        elif direction == Direction.CCW:
            self.pins['dirpin'].off()
        else:
            raise ValueError("Direction is not valid %s", direction)
        time.sleep(StepperMotorTB6560.delay)  # sleep 5us
        self.pins['steppin'].on()
        time.sleep(StepperMotorTB6560.delay)  # sleep 5us
        self.pins['steppin'].off()

    def sleepmode(self, state):
        sleeppin = self.pins.get('sleeppin')
        if sleeppin is None:
            return
        if state:
            sleeppin.off()
        else:
            sleeppin.on()
        time.sleep(0.002)  # 2ms delay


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