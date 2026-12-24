"""Whole-number model of the flying, done once in the gap between pictures.

The aircraft always moves the way its nose points, at a fixed speed, and turns towards
its lower wing. Left and right bank it, down lifts the nose, up lowers it.

It touches down when its height falls below LOW. On the runway, with the wings and the
nose nearly level, it has landed: it rolls out and stops. Anywhere else, or steeper, it
has crashed, and nothing moves until start is pressed.

Units are those of ground.py. Speed is in 1/8192 of a square per picture.
"""
from typing import NamedTuple

import ground as g

ROLL_RATE = 128             # per picture, 42 degrees a second
PITCH_RATE = 64
LOW = 384                   # about 1/11 of a square: the eye when the wheels touch
FRACTION = 6                # fraction bits of a movement, in 1/4096 of a square
WORLD = (1 << 20) - 1


class State(NamedTuple):
    """Has the fields of ground.Pose, so it can be drawn. 114 bits in all."""
    east: int
    north: int
    height: int             # at least LOW, or 256 if landed or crashed
    heading: int
    pitch: int
    roll: int
    speed: int              # 0 to 255
    landed: int
    crashed: int


class Buttons(NamedTuple):
    left: bool = False
    right: bool = False
    up: bool = False
    down: bool = False
    start: bool = False


# Level, 2 squares high, 16 squares before the runway and in line with it.
START = State(2048, -65536 & WORLD, 8192, 0, 0, 0, 160, 0, 0)


def signed(angle):
    return (angle + 32768 & 65535) - 32768


def fly(state, buttons, lean):
    """The state for the next picture. `lean` is D's step to the right in the last one,
    which is the sine of the bank."""
    if buttons.up and buttons.down:
        buttons = Buttons()             # what the gamepad board says when no gamepad is there
    if buttons.start:
        return START
    if state.crashed:
        return state

    ahead, climb = g.rotate(state.speed << FRACTION - 1, 0, state.pitch)
    north, east = g.rotate(ahead, 0, state.heading)
    half = 1 << FRACTION - 1
    east = state.east + (east + half >> FRACTION) & WORLD
    north = state.north + (north + half >> FRACTION) & WORLD
    heading = state.heading + (lean + 8 >> 4) & 65535
    height, pitch, roll, speed = state[2], signed(state.pitch), signed(state.roll), state.speed

    if state.landed:
        pitch -= pitch >> 3
        roll -= roll >> 3
        speed -= speed > 0
        return State(east, north, height, heading, pitch & 65535, roll & 65535, speed, 1, 0)

    if height < 65280 or pitch < 0:                             # no climbing out of the top
        height += climb + half >> FRACTION
    pitch += PITCH_RATE * (buttons.down - buttons.up)
    roll += ROLL_RATE * (buttons.right - buttons.left)
    low = height < LOW
    level = -1024 <= signed(pitch) < 1024 and -2048 <= signed(roll) < 2048
    good = level and east < 4096 and north < g.RUNWAY_LENGTH * 4096
    return State(east, north, height, heading, pitch & 65535, roll & 65535, speed,
                 int(low and good), int(low and not good))
