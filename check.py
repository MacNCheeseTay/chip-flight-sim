"""Checks for ground.py. Run: py -3.13 check.py [number of random views]

1. ground.py uses no float or division operators, and no * in its line and pixel code.
2. Every pixel matches one computed with a true division.
3. Ground points and haze land where an exact floating-point camera puts them.
4. The aircraft moves the way its nose points, and lands or crashes when it should.
Register sizes and the one-square-per-pixel rule are asserted inside ground.py itself.
"""
import ast
import random
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import flight as f
import ground as g

Y, X = np.mgrid[0:g.HEIGHT, 0:g.WIDTH]
DITHER = np.array(g.BAYER)[Y & 3, X & 3]


def check_operations():
    tree = ast.parse(Path(g.__file__).read_text())
    for function in [f for f in tree.body if isinstance(f, ast.FunctionDef)]:
        banned = [ast.Div, ast.FloorDiv, ast.Mod, ast.Pow]
        if function.name in ("split", "line_setup", "advance", "ground_colour", "scan_line", "render"):
            banned.append(ast.Mult)
        for node in ast.walk(function):
            assert not isinstance(node, tuple(banned)), (function.name, type(node).__name__)
            assert not (isinstance(node, ast.Constant) and isinstance(node.value, float))


def check_ties():
    """Exact ties are too rare for random views to meet."""
    assert g.split(1500, 0, 500, 0) == (0, 0, 3)
    flat = g.Plane(0, 0, 0)
    assert g.line_setup(g.Frame(g.Plane(500, 0, 0), flat, flat, 500, 0, 0), 500, 0, 0)


def check_flight():
    rng = random.Random(2)
    for _ in range(2000):
        turn = lambda: rng.randrange(65536)
        state = f.START._replace(east=9 << 16, north=9 << 16, height=30000, heading=turn(), pitch=turn(),
                                 roll=turn(), speed=rng.randrange(256))
        moved = f.fly(state, f.Buttons(), 0)
        heading, pitch = (a * 2 * np.pi / 65536 for a in (state.heading, state.pitch))
        level = np.cos(pitch) * state.speed / 2
        exact = level * np.sin(heading), level * np.cos(heading), np.sin(pitch) * state.speed / 2
        assert all(abs(b - a - c) < 0.6 for a, b, c in zip(state, moved, exact)), state

    # One unit above the ground, nose 5 degrees down, over the first square of the runway.
    touch = f.START._replace(north=2000, height=f.LOW, pitch=-900 & 65535)
    ends = lambda **change: f.fly(touch._replace(**change), f.Buttons(), 0)[-2:]
    assert ends() == (1, 0) and ends(height=1000) == (0, 0)
    assert ends(roll=2047) == ends(roll=-2048 & 65535) == ends(pitch=-1024 & 65535) == (1, 0)
    assert ends(roll=2048) == ends(roll=-2049 & 65535) == ends(pitch=-1025 & 65535) == (0, 1)
    assert ends(east=4095) == ends(north=(32 << 12) - 81) == (1, 0)
    assert ends(east=4096) == ends(north=-100 & f.WORLD) == ends(north=32 << 12) == (0, 1)

    state = f.fly(touch, f.Buttons(), 0)
    for _ in range(200):
        state = f.fly(state, f.Buttons(left=True, up=True), 0)
    assert state.landed and state.speed == 0 and state.roll < 8 and state.pitch < 8, state
    top = f.START._replace(height=65535, pitch=8000)
    assert f.fly(top, f.Buttons(), 0).height == 65535 > f.fly(top._replace(pitch=-8000 & 65535), f.Buttons(), 0).height
    wreck = f.START._replace(crashed=1)
    assert f.fly(wreck, f.Buttons(left=True), 500) == wreck and f.fly(wreck, f.Buttons(start=True), 0) == f.START


# Views 128 squares from the runway on either side, and one that sees the farthest square.
POSES = [g.Pose(655360, 65536, 65535, 49152, -5461, -3000), g.Pose(65536, 589824, 65535, 49152, -5461, 0),
         g.Pose(270336, 73727, 65535, 45624, -8664, 28502)]


def random_pose(rng):
    """Any attitude. Three views in four are near the runway, two thirds of those
    face it."""
    turn = lambda: rng.randrange(65536)
    height = int(2 ** rng.uniform(8, 16))
    pose = g.Pose(rng.randrange(1 << 20), rng.randrange(1 << 20), height, turn(),
                  rng.randrange(-16384, 16385), turn())
    kind = rng.randrange(4)
    if kind:
        # The haze hides everything beyond about 15 * sqrt(height) squares.
        angle, distance = rng.uniform(0, 2 * np.pi), rng.uniform(0, 10) * (height / 4096) ** 0.5
        east = 0.5 - distance * np.sin(angle)
        north = rng.uniform(0, g.RUNWAY_LENGTH) - distance * np.cos(angle)
        pose = pose._replace(east=int(east * 4096) & 0xFFFFF, north=int(north * 4096) & 0xFFFFF)
        if kind > 1:
            pose = pose._replace(heading=int(angle * 65536 / 2 / np.pi) & 65535,
                                 pitch=rng.randrange(-8192, 2048))
    return pose


def values(plane):
    return plane.start + X * plane.dx + Y * plane.dy


def by_division(pose, frame):
    """The picture by a true division at every pixel. Fast enough to fly live (play.py):
    a quotient of numbers this small is never rounded up to a whole one."""
    d, e, n = (values(p).astype(float) for p in frame[:3])
    dither = DITHER * (frame.haze >> 4)
    picture = np.where(-d > dither, g.SKY, g.HAZE).astype(np.uint8)
    seen = d >= frame.haze + dither
    e, n = e[seen] / d[seen], n[seen] / d[seen]
    east = np.floor(e).astype(int) + (pose.east >> 13) * 2 & 255
    north = np.floor(n).astype(int) + (pose.north >> 13) * 2 & 255
    colour = np.where(east + north & 1, g.LIGHT, g.DARK)
    on = np.flatnonzero((east == 0) & (north < 32))
    # Sixteenths of the width, as a distance from the centre line: 0 to 7 on either side.
    part = np.floor(e[on] % 1 * 16)
    out = np.where(part < 8, 7 - part, part - 8)
    bars = (north[on] == 0) | (north[on] == 31)
    white = np.where(bars, out % 2 == 1, (out == 0) & (north[on] % 2 == 0))
    colour[on] = np.where(white, g.WHITE, g.ASPHALT)
    picture[seen] = colour
    return picture


def camera(pose):
    """Right, up and forward as exact east, north, up columns."""
    heading, pitch, roll = np.array(pose[3:]) * 2 * np.pi / 65536
    about = lambda c, s: (np.cos(c), np.sin(s))
    c, s = about(roll, roll)
    rolled = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])           # right, up, forward
    c, s = about(pitch, pitch)
    pitched = np.array([[1, 0, 0], [0, -s, c], [0, c, s]])          # to side, ahead, up
    c, s = about(heading, heading)
    turned = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])           # to east, north, up
    return turned @ pitched @ rolled


def ground_shift(pose, frame):
    """Pixels between where the model draws a ground point and where it belongs."""
    d, e, n = (values(p).astype(float) for p in frame[:3])
    seen = d >= frame.haze
    if not seen.any():
        return np.zeros(1)
    d, e, n = d[seen], e[seen], n[seen]
    offset = [(p & 8191) / 4096 for p in pose[:2]]
    point = np.stack([e / d - offset[0], n / d - offset[1], np.full(d.shape, -pose.height / 4096)])
    right, up, forward = camera(pose).T @ point
    assert (forward > 0).all(), pose
    x = g.WIDTH / 2 + g.FOCAL * right / forward
    y = g.HEIGHT / 2 - g.FOCAL * up / forward
    return np.hypot(x - X[seen], y - Y[seen])


def check_view(pose):
    frame = g.frame_setup(pose)
    assert abs(frame.haze - 2 ** g.FRAC * (1300 * pose.height / 4096) ** 0.5) <= 1, pose
    drawn = np.frombuffer(g.render(pose), np.uint8).reshape(g.HEIGHT, g.WIDTH)
    wrong = int((drawn != by_division(pose, frame)).sum())
    shift = ground_shift(pose, frame)
    return pose, wrong, int((drawn >= g.DARK).sum()), np.percentile(shift, 99), shift.max(), int((drawn >= g.ASPHALT).sum())


if __name__ == "__main__":
    check_operations()
    check_ties()
    check_flight()
    rng = random.Random(1)
    poses = POSES + [random_pose(rng) for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 200)]
    with Pool() as pool:
        results = pool.map(check_view, poses, chunksize=1)
    wrong = sum(r[1] for r in results)
    print(f"{len(poses)} views, {sum(r[2] for r in results):,} ground pixels, "
          f"{sum(r[5] for r in results):,} of them runway, {wrong} differ from true division")
    p99 = sorted(r[3] for r in results if r[2])
    worst = max(results, key=lambda r: r[4])
    print(f"ground shift in pixels, 99th percentile over {len(p99)} views with ground: "
          f"median view {p99[len(p99) // 2]:.2f}, worst view {p99[-1]:.2f}")
    print(f"worst single pixel {worst[4]:.2f} at {worst[0]}")
    assert wrong == 0
    # Rounding shows more near the ground, where one square covers more of the screen.
    assert all(r[4] < 0.25 + 1000 / r[0].height for r in results)
