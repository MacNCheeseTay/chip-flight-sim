"""Draws a descending S-turn onto the runway to flight.webp and four stills to stills.png."""
from math import pi, sin, cos, tan
from multiprocessing import Pool

from PIL import Image

import ground as g

TURN = 65536
FPS = 25
SECONDS = 12
TURNING = 9             # seconds of turns before the straight final approach
# Two bits each of red, green and blue, as on a Tiny Tapeout VGA board.
PALETTE = [level * 85 for colour in ((1, 2, 3), (2, 3, 3), (0, 1, 0), (1, 2, 0), (1, 1, 1), (3, 3, 3)) for level in colour]


def degrees(angle):
    return round(angle * TURN / 360)


def picture(pose):
    image = Image.frombytes("P", (g.WIDTH, g.HEIGHT), g.render(pose))
    image.putpalette(PALETTE)
    return image


def flight():
    """Poses of a coordinated turn left then right, then straight, from 3 squares high down
    to 0.1. Ends on the centre line, 3 squares down the runway, heading north."""
    path = []
    east = north = heading = 0.0
    speed, height = 1.2, 3.0                                # squares per second, squares
    for i in range(FPS * SECONDS):
        roll = -50 * sin(2 * pi * min(i / (FPS * TURNING), 1))
        heading += 0.9 * tan(roll * pi / 180) / FPS         # radians
        east += speed * sin(heading) / FPS
        north += speed * cos(heading) / FPS
        height += (0.1 - height) * 0.35 / FPS
        path.append((east, north, height, heading * 180 / pi, roll))
    return [g.Pose(round((e + 0.5 - east) * 4096), round((n + 3 - north) * 4096), round(h * 4096),
                   degrees(a), degrees(-6), degrees(r)) for e, n, h, a, r in path]


if __name__ == "__main__":
    stills = [g.Pose(round(e * 4096), round(n * 4096), round(h * 4096), degrees(a), degrees(p), degrees(r))
              for e, n, h, a, p, r in ((-2.5, -3.5, 1.5, 30, -14, 35), (0.5, -3, 0.35, 0, -6, 0),
                                       (6, 14, 4, -60, -22, -40), (0.7, 1.2, 0.12, -3, -2, 4))]
    with Pool() as pool:
        frames = pool.map(picture, flight(), chunksize=4)
        corners = pool.map(picture, stills)
    frames[0].save("flight.webp", save_all=True, append_images=frames[1:], duration=1000 // FPS,
                   loop=0, lossless=True, method=0)
    sheet = Image.new("RGB", (g.WIDTH * 2, g.HEIGHT * 2))
    for i, image in enumerate(corners):
        sheet.paste(image, (g.WIDTH * (i % 2), g.HEIGHT * (i // 2)))
    sheet.save("stills.png")
