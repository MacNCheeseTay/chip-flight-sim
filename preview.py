"""Draws a descending S-turn to flight.webp and four stills to stills.png."""
from math import pi, sin, cos, tan
from multiprocessing import Pool

from PIL import Image

import ground as g

TURN = 65536
FPS = 25
SECONDS = 12
# Two bits each of red, green and blue, as on a Tiny Tapeout VGA board.
PALETTE = [level * 85 for colour in ((1, 2, 3), (2, 3, 3), (0, 1, 0), (1, 2, 0)) for level in colour]


def degrees(angle):
    return round(angle * TURN / 360)


def picture(pose):
    image = Image.frombytes("P", (g.WIDTH, g.HEIGHT), g.render(pose))
    image.putpalette(PALETTE)
    return image


def flight():
    """Poses of a coordinated turn left then right, from 3 squares high down to 0.1."""
    east = north = heading = 0.0
    speed, height = 1.2, 3.0                                # squares per second, squares
    for i in range(FPS * SECONDS):
        done = i / (FPS * SECONDS)
        roll = -50 * sin(2 * pi * done) * (1 - done ** 6)
        heading += 0.9 * tan(roll * pi / 180) / FPS         # radians
        east += speed * sin(heading) / FPS
        north += speed * cos(heading) / FPS
        height += (0.1 - height) * 0.35 / FPS
        yield g.Pose(round(east * 4096), round(north * 4096), round(height * 4096),
                     degrees(heading * 180 / pi), degrees(-6), degrees(roll))


if __name__ == "__main__":
    stills = [g.Pose(0, 0, round(h * 4096), degrees(20), degrees(p), degrees(r))
              for h, p, r in ((1, -6, 0), (1, -6, 45), (0.1, -3, -10), (8, -15, 60))]
    with Pool() as pool:
        frames = pool.map(picture, flight(), chunksize=4)
        corners = pool.map(picture, stills)
    frames[0].save("flight.webp", save_all=True, append_images=frames[1:], duration=1000 // FPS,
                   loop=0, lossless=True, method=0)
    sheet = Image.new("RGB", (g.WIDTH * 2, g.HEIGHT * 2))
    for i, image in enumerate(corners):
        sheet.paste(image, (g.WIDTH * (i % 2), g.HEIGHT * (i // 2)))
    sheet.save("stills.png")
