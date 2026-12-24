"""Flies a turn onto the runway with the gamepad buttons and draws it to flight.webp, and
four stills to stills.png."""
from math import atan2, pi
from multiprocessing import Pool

from PIL import Image

import flight as f
import ground as g

FPS = 30                # every second picture of the chip
# Two bits each of red, green and blue, as on a Tiny Tapeout VGA board.
PALETTE = [tuple(level * 85 for level in colour) for colour in
           ((1, 2, 3), (2, 3, 3), (0, 1, 0), (1, 2, 0), (1, 1, 1), (3, 3, 3))]
CRASHED = [(255, 85, 85)] + PALETTE[1:]


def degrees(angle):
    return round(angle * 65536 / 360)


def picture(state):
    image = Image.frombytes("P", (g.WIDTH, g.HEIGHT), g.render(state))
    image.putpalette(sum(PALETTE, ()))
    return image


def pilot(state):
    """Buttons that bring the aircraft to the centre line and down on the third square."""
    aside = (state.east - f.START.east + (1 << 19) & f.WORLD) - (1 << 19)
    ahead = 10240 - ((state.north + (1 << 19) & f.WORLD) - (1 << 19))
    near = lambda value, limit: max(-limit, min(limit, value))
    course = near(-aside * 3 // 2, 16384)
    roll = near((course - f.signed(state.heading)) * 3, 8000) - f.signed(state.roll)
    path = -round(atan2(state.height - f.LOW + 80, max(ahead, 1)) * 32768 / pi)
    pitch = near(path, 900) - f.signed(state.pitch)
    return f.Buttons(roll < -100, roll > 100, pitch < -50, pitch > 50)


def approach():
    state = f.START._replace(east=6 << 12, north=-6 << 12 & f.WORLD, height=5000, heading=degrees(-90) & 65535)
    states, lean = [], 0
    while not state.crashed and not (state.landed and state.speed == 0):
        state = f.fly(state, pilot(state), lean)
        lean = g.frame_setup(state).d.dx
        states.append(state)
    return states


if __name__ == "__main__":
    stills = [g.Pose(round(e * 4096), round(n * 4096), round(h * 4096), degrees(a), degrees(p), degrees(r))
              for e, n, h, a, p, r in ((-2.5, -3.5, 1.5, 30, -14, 35), (0.5, -3, 0.35, 0, -6, 0),
                                       (6, 14, 4, -60, -22, -40), (0.7, 1.2, 0.12, -3, -2, 4))]
    with Pool() as pool:
        frames = pool.map(picture, approach()[::2], chunksize=4)
        corners = pool.map(picture, stills)
    frames[0].save("flight.webp", save_all=True, append_images=frames[1:], duration=1000 // FPS,
                   loop=0, lossless=True, method=0)
    sheet = Image.new("RGB", (g.WIDTH * 2, g.HEIGHT * 2))
    for i, image in enumerate(corners):
        sheet.paste(image, (g.WIDTH * (i % 2), g.HEIGHT * (i // 2)))
    sheet.save("stills.png")
