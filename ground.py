"""Whole-number model of a runway on a banked checkerboard, written the way a chip would draw it.

Every pixel looks along a ray. The ray meets the flat ground at

    east = E / D        north = N / D

where D is how steeply the ray points down, and D, E and N each grow by a fixed step
from one pixel to the next. A square is dark or light depending on whether
floor(E / D) + floor(N / D) is odd or even, and the runway is one row of 32 squares.

Dividing at every pixel is too expensive, so the model keeps the remainder of the
last division and corrects it (see `advance`). Long divisions happen only in the gap
between lines, one bit at a time, using subtraction.

Work is split by when the chip has time for it:
    frame_setup   once per frame, multiplications and one square root allowed
    line_setup    in the gap before each line, additions and shifts only
    scan_line     once per pixel, additions and comparisons only

Units: distances are 1/4096 of a square, angles are 1/65536 of a turn. The world repeats
every 256 squares. The runway is square 0 to the east and squares 0 to 31 to the north.
"""
from math import isqrt
from typing import NamedTuple

WIDTH, HEIGHT = 640, 480
FOCAL = 512             # pixels from eye to screen: 64 degrees of view across
FRAC = 11               # fraction bits kept in D, E, N and their steps
WORK = 20               # fraction bits used while setting up a frame
QUOTIENT_BITS = 8       # squares between the eye and the haze: -128 to 127

RUNWAY_LENGTH = 32

SKY, HAZE, DARK, LIGHT, ASPHALT, WHITE = range(6)
BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))

# atan(1/2^i) in 1/2^20 of a turn, and the shrink factor that undoes CORDIC's growth
ATAN = (131072, 77376, 40884, 20753, 10417, 5213, 2607, 1304,
        652, 326, 163, 81, 41, 20, 10, 5)
CORDIC_SHRINK = 39797   # / 65536

# Signed register sizes. `reg` stops the model if a value would not fit.
D_BITS = 22
LINE_BITS = 26          # E and N at the start of a line
REMAINDER_BITS = 22
STEP_BITS = 19          # change of the remainder per pixel
DIVIDE_BITS = 29        # shared by both divisions, used only between lines
# Also needed: steps of D 13 bits, steps of E and N 17, haze 19 unsigned, column 11.


class Pose(NamedTuple):
    east: int
    north: int
    height: int         # 256 (1/16 square) to 65535 (16 squares)
    heading: int        # clockwise from north
    pitch: int          # nose up is positive
    roll: int           # right wing down is positive


class Plane(NamedTuple):
    """A value that changes by a fixed step per pixel."""
    start: int          # at the top left pixel
    dx: int             # one pixel right
    dy: int             # one line down


class Frame(NamedTuple):
    d: Plane
    e: Plane
    n: Plane
    haze: int           # ground with D below this is hidden
    east: int           # whole squares of the position, always even
    north: int


def reg(value, bits):
    assert -(1 << bits - 1) <= value < 1 << bits - 1, f"{value} does not fit in {bits} bits"
    return value


# ---- once per frame ---------------------------------------------------------------

def rotate(x, y, angle):
    """Turn (x, y) anticlockwise by angle, using shifts and additions (CORDIC)."""
    angle = (angle + 32768 & 65535) - 32768
    if not -16384 <= angle < 16384:
        x, y = -x, -y
        angle += -32768 if angle > 0 else 32768
    angle <<= 4
    for i, step in enumerate(ATAN):
        if angle >= 0:
            x, y, angle = x - (y >> i), y + (x >> i), angle - step
        else:
            x, y, angle = x + (y >> i), y - (x >> i), angle + step
    return x * CORDIC_SHRINK >> 16, y * CORDIC_SHRINK >> 16


def plane(right, up, forward):
    """Steps and top left value, from the parts along the camera's three directions."""
    half = 1 << WORK - FRAC - 1
    dx = right + half >> WORK - FRAC
    dy = -up + half >> WORK - FRAC
    centre = forward * FOCAL + half >> WORK - FRAC
    return Plane(centre - dx * (WIDTH >> 1) - dy * (HEIGHT >> 1), dx, dy)


def frame_setup(pose):
    assert 256 <= pose.height < 65536
    height = pose.height << WORK - 12

    # How far down the camera's right, up and forward directions point.
    cos_pitch, sin_pitch = rotate(1 << WORK, 0, pose.pitch)
    up_z, right_z = rotate(cos_pitch, 0, pose.roll)
    d = plane(right_z, -up_z, -sin_pitch)

    # The same directions along the ground, times height: (sideways, ahead) of the nose.
    right_side, up_side = rotate(height, 0, pose.roll)
    forward_ahead, tilt = rotate(height, 0, pose.pitch)
    up_ahead, right_ahead = rotate(tilt, 0, pose.roll)
    # Heading runs clockwise, so north and east swap places in the turn.
    ground = [rotate(ahead, side, pose.heading) for side, ahead in
              ((right_side, right_ahead), (up_side, -up_ahead), (0, forward_ahead))]

    # Adding position * D to E moves the pattern by position. Colours repeat every 2 squares,
    # so larger steps are left for scan_line, which adds them to the count of squares.
    # D's steps are used as rounded, or edges near the ground shift by several pixels.
    down = (d.dx << WORK - FRAC, -d.dy << WORK - FRAC, -sin_pitch)

    def moved(axis, position):
        position &= 8191
        return plane(*(g[axis] + (position * z >> 12) for g, z in zip(ground, down)))

    # Haze starts where one pixel would cross half a square. A ray is at most 650 long,
    # so a pixel crosses at most height * 650 / D^2 squares.
    haze = isqrt(1300 * pose.height << 2 * FRAC - 12)
    return Frame(d, moved(1, pose.east), moved(0, pose.north), haze,
                 pose.east >> 13 << 1, pose.north >> 13 << 1)


# ---- in the gap before each line --------------------------------------------------

def split(value, value_step, d, d_step):
    """Divide value by d. Returns the remainder, its change per pixel, and the whole squares."""
    # step may pass STEP_BITS until the loop ends: its register must wrap, not saturate.
    remainder = reg(value + (d << QUOTIENT_BITS - 1), DIVIDE_BITS)
    step = value_step + (d_step << QUOTIENT_BITS - 1)
    squares = -1 << QUOTIENT_BITS - 1
    for bit in reversed(range(QUOTIENT_BITS)):
        if remainder >= d << bit:
            remainder -= d << bit
            step -= d_step << bit
            squares += 1 << bit
    return reg(remainder, REMAINDER_BITS), reg(step, STEP_BITS), squares


def line_setup(frame, d, e, n):
    """Find the first pixel of clear ground on this line and do its two divisions.

    Takes D, E and N at the left edge. Returns (column, east state, north state),
    or None if the line has no ground.
    """
    column = 0
    if d < frame.haze:
        if frame.d.dx <= 0:
            return None
        for bit in reversed(range(10)):
            if d + (frame.d.dx << bit) < frame.haze:
                column += 1 << bit
                d += frame.d.dx << bit
                e += frame.e.dx << bit
                n += frame.n.dx << bit
        column += 1
        if column >= WIDTH:
            return None
        d += frame.d.dx
        e += frame.e.dx
        n += frame.n.dx
    return column, split(e, frame.e.dx, d, frame.d.dx), split(n, frame.n.dx, d, frame.d.dx)


# ---- once per pixel ---------------------------------------------------------------

def advance(remainder, step, squares, d, d_step):
    """Move one pixel right. The haze guarantees at most one square is crossed."""
    remainder = reg(remainder + step, REMAINDER_BITS)
    if remainder < 0:
        remainder += d
        step += d_step
        squares -= 1
    elif remainder >= d:
        remainder -= d
        step -= d_step
        squares += 1
    assert 0 <= remainder < d, "crossed more than one square in one pixel"
    return remainder, reg(step, STEP_BITS), squares


def ground_colour(east, north, remainder, d):
    """Colour in a square, where remainder / d is how far across it the point is."""
    if east or north >= RUNWAY_LENGTH:
        return LIGHT if east + north & 1 else DARK
    # Which sixteenth of the width this is: four more places of the division.
    part = 0
    for _ in range(4):
        remainder <<= 1
        part <<= 1
        if remainder >= d:
            remainder -= d
            part += 1
    if north in (0, RUNWAY_LENGTH - 1):
        white = part >> 3 == part & 1               # eight bars, the same from both sides
    else:
        white = part in (7, 8) and not north & 1    # centre line, one square on, one off
    return WHITE if white else ASPHALT


def scan_line(frame, y, d, ground):
    column, east, north = ground or (WIDTH, None, None)
    # haze / 16 times each table entry, as shifts and additions
    dither = [sum(frame.haze >> 4 << k for k in range(4) if b >> k & 1) for b in BAYER[y & 3]]
    pixels = bytearray()
    for x in range(WIDTH):
        if d >= frame.haze and x != column:
            east = advance(*east, d, frame.d.dx)
            north = advance(*north, d, frame.d.dx)
        if d >= frame.haze + dither[x & 3]:
            pixels.append(ground_colour(east[2] + frame.east & 255, north[2] + frame.north & 255, east[0], d))
        elif -d > dither[x & 3]:
            pixels.append(SKY)
        else:
            pixels.append(HAZE)
        d = reg(d + frame.d.dx, D_BITS)
    return pixels


def render(pose):
    """One frame as WIDTH * HEIGHT bytes, each one of the six colours from SKY to WHITE."""
    frame = frame_setup(pose)
    d, e, n = frame.d.start, frame.e.start, frame.n.start
    pixels = bytearray()
    for y in range(HEIGHT):
        reg(d, D_BITS), reg(e, LINE_BITS), reg(n, LINE_BITS)
        pixels += scan_line(frame, y, d, line_setup(frame, d, e, n))
        d += frame.d.dy
        e += frame.e.dy
        n += frame.n.dy
    return bytes(pixels)
