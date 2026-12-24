"""Checks for ground.py. Run: py -3.13 check.py [number of random views]

1. ground.py uses no float or division operators, and no * in its line and pixel code.
2. Every pixel matches one computed with a true division.
3. Ground points and haze land where an exact floating-point camera puts them.
Register sizes and the one-square-per-pixel rule are asserted inside ground.py itself.
"""
import ast
import random
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import ground as g

Y, X = np.mgrid[0:g.HEIGHT, 0:g.WIDTH]


def check_operations():
    tree = ast.parse(Path(g.__file__).read_text())
    for function in [f for f in tree.body if isinstance(f, ast.FunctionDef)]:
        banned = [ast.Div, ast.FloorDiv, ast.Mod, ast.Pow]
        if function.name in ("split", "line_setup", "advance", "scan_line", "render"):
            banned.append(ast.Mult)
        for node in ast.walk(function):
            assert not isinstance(node, tuple(banned)), (function.name, type(node).__name__)
            assert not (isinstance(node, ast.Constant) and isinstance(node.value, float))


def check_ties():
    """Exact ties are too rare for random views to meet."""
    assert g.split(1500, 0, 500, 0) == (0, 0, True)
    flat = g.Plane(0, 0, 0)
    assert g.line_setup(g.Frame(g.Plane(500, 0, 0), flat, flat, 500), 500, 0, 0)


def random_pose(rng):
    turn = lambda: rng.randrange(65536)
    return g.Pose(turn(), turn(), int(2 ** rng.uniform(8, 16)), turn(),
                  rng.randrange(-16384, 16385), turn())


def values(plane):
    return plane.start + X * plane.dx + Y * plane.dy


def by_division(frame):
    d, e, n = (values(p) for p in frame[:3])
    dither = np.array(g.BAYER)[Y & 3, X & 3] * (frame.haze >> 4)
    safe = np.maximum(d, 1)
    squares = np.where((e // safe + n // safe) & 1, g.LIGHT, g.DARK)
    return np.where(d >= frame.haze + dither, squares, np.where(-d > dither, g.SKY, g.HAZE))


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
    wrong = int((drawn != by_division(frame)).sum())
    shift = ground_shift(pose, frame)
    return pose, wrong, int((drawn >= g.DARK).sum()), np.percentile(shift, 99), shift.max()


if __name__ == "__main__":
    check_operations()
    check_ties()
    rng = random.Random(1)
    poses = [random_pose(rng) for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 200)]
    with Pool() as pool:
        results = pool.map(check_view, poses, chunksize=1)
    wrong = sum(r[1] for r in results)
    print(f"{len(poses)} views, {sum(r[2] for r in results):,} ground pixels, {wrong} differ from true division")
    p99 = sorted(r[3] for r in results if r[2])
    worst = max(results, key=lambda r: r[4])
    print(f"ground shift in pixels, 99th percentile over {len(p99)} views with ground: "
          f"median view {p99[len(p99) // 2]:.2f}, worst view {p99[-1]:.2f}")
    print(f"worst single pixel {worst[4]:.2f} at {worst[0]}")
    assert wrong == 0
    # Rounding shows more near the ground, where one square covers more of the screen.
    assert all(r[4] < 0.25 + 1000 / r[0].height for r in results)
