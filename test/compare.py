"""Checks that the chip draws exactly what ground.py draws.

Run: python test/compare.py [number of random views]
Needs iverilog and vvp on the path. With GATES=yes it tests the finished chip's netlist.
"""
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import ground as g  # noqa: E402

BUILD = HERE / "sim_build"
RGB = {g.SKY: 0b011011, g.HAZE: 0b101111, g.DARK: 0b000100, g.LIGHT: 0b011000, g.ASPHALT: 0b010101, g.WHITE: 0b111111}

# First the view after reset. Then corners of the allowed range, lines that run along the
# edge of the haze, and views that need the top bit or the last rounding of some number.
# Last the runway from both ends and its middle, once with the edge of a bar exactly on a
# pixel, places where a lost bit would draw another, and the farthest square ever seen.
POSES = [
    g.Pose(-10240, -14336, 6144, 5461, -2549, 6372), g.Pose(8191, 8191, 65535, 0, 0, 16384),
    g.Pose(1, 8190, 256, 65535, 16384, 32768), g.Pose(4095, 4096, 65535, 16384, -16384, 0),
    g.Pose(33454, 13040, 304, 26758, -7172, 22192), g.Pose(58496, 60988, 1224, 54578, -5648, 20733),
    g.Pose(2122, 8108, 256, 20943, -11590, 32635), g.Pose(100, 200, 9000, 49152, -900, 65535),
    g.Pose(34125, 44503, 326, 56303, 32423, 21705), g.Pose(65404, 49700, 277, 21359, 64728, 55727),
    g.Pose(4095, 4096, 65535, 32770, 32768, 32766), g.Pose(29006, 44697, 14570, 32587, 34977, 56978),
    g.Pose(0, 8190, 65535, 32768, 49150, 16381), g.Pose(49901, 9490, 334, 45698, 31958, 2255),
    g.Pose(8191, 8190, 257, 16381, 0, 49155), g.Pose(7580, 840, 61853, 10592, -622, 25962),
    g.Pose(18335, 20563, 294, 64745, 2415, 10893), g.Pose(4095, 0, 65535, 16382, 32767, 16386),
    g.Pose(3840, -4096, 1024, 0, -1092, 0), g.Pose(12288, 163840, 10240, 35863, -2549, 3277),
    g.Pose(131072, 65536, 65535, 16384, -5461, 3000), g.Pose(131072, 262144, 65535, 49152, -5461, 0),
    g.Pose(655360, 65536, 65535, 49152, -5461, -3000), g.Pose(65536, 589824, 65535, 49152, -5461, 0),
    g.Pose(2048, 53548, 1500, 1000, -3000, 2000), g.Pose(270336, 73727, 65535, 45624, -8664, 28502),
]
HOW = {POSES[0]: ["+still"], POSES[1]: ["+late"]}


def random_pose(rng):
    turn = lambda: rng.randrange(65536)
    return g.Pose(rng.randrange(-24576, 28672), rng.randrange(-32768, 163840), int(2 ** rng.uniform(8, 16)),
                  turn(), rng.randrange(-8192, 4096), turn())


def pose_bits(pose):
    bits = 0
    for value, width in zip(pose, (20, 20, 16, 16, 16, 16)):
        bits = bits << width | value & (1 << width) - 1
    return bits


def build():
    BUILD.mkdir(exist_ok=True)
    if os.environ.get("GATES") == "yes":
        pdk = os.environ["PDK"]
        cells = Path(os.environ["PDK_ROOT"], pdk, "libs.ref", f"{pdk[4:]}_stdcell", "verilog")
        sources = [*cells.glob("*_udp.v"), cells / f"{pdk[4:]}_stdcell.v", HERE / "gate_level_netlist.v"]
        flags = ["-DFUNCTIONAL", "-DSIM"]
    else:
        sources, flags = sorted(HERE.parent.glob("src/*.v")), []
    subprocess.run(["iverilog", "-g2012", *flags, "-o", BUILD / "tb.vvp", *sources, HERE / "tb.v"], check=True)


def view(job):
    number, pose = job
    out = BUILD / f"{number}.bin"
    log = subprocess.run(["vvp", BUILD / "tb.vvp", f"+pose={pose_bits(pose):x}", f"+out={out.as_posix()}", *HOW.get(pose, [])],
                         capture_output=True, text=True, check=True).stdout
    assert "clocks per picture 420000" in log, log
    drawn, wanted = out.read_bytes(), g.render(pose)
    if "+late" in HOW.get(pose, []):
        wanted = g.render(POSES[0]) + wanted        # the view after reset must stay whole
    assert len(drawn) == len(wanted), len(drawn)
    out.unlink()
    return pose, sum(a != 64 | RGB[b] for a, b in zip(drawn, wanted))


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    rng = random.Random(count)
    poses = POSES + [random_pose(rng) for _ in range(count)]
    if os.environ.get("GATES") == "yes":
        poses = [POSES[0], *POSES[4:6]]     # thousands of cells make this many times slower
    build()
    failed = 0
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for pose, wrong in pool.map(view, enumerate(poses)):
            failed += wrong > 0
            if wrong:
                print(f"{wrong} wrong pixels at {pose}")
    print(f"{len(poses)} views, {failed} with wrong pixels")
    failure = '<failure message="wrong pixels"/>' if failed else ""
    (HERE / "results.xml").write_text(
        f'<testsuites><testsuite name="pixels"><testcase name="all views">{failure}</testcase></testsuite></testsuites>\n')
    sys.exit(failed > 0)
