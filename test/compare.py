"""Checks that the chip flies and draws exactly like flight.py and ground.py.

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
import flight as f  # noqa: E402
import ground as g  # noqa: E402

BUILD = HERE / "sim_build"
GATES = os.environ.get("GATES") == "yes"
RGB = [0b011011, 0b101111, 0b000100, 0b011000, 0b010101, 0b111111]     # SKY to WHITE
RED_SKY = 0b110101
WIDTHS = 20, 20, 16, 16, 16, 16, 8, 1, 1

# Corners of the allowed range, lines that run along the edge of the haze, and views that
# need the top bit or the last rounding of some number. Then the runway from both ends and
# its middle, once with the edge of a bar exactly on a pixel, places where a lost bit would
# draw another, and the farthest square ever seen.
POSES = [
    (-10240, -14336, 6144, 5461, -2549, 6372), (8191, 8191, 65535, 0, 0, 16384),
    (1, 8190, 256, 65535, 16384, 32768), (4095, 4096, 65535, 16384, -16384, 0),
    (33454, 13040, 304, 26758, -7172, 22192), (58496, 60988, 1224, 54578, -5648, 20733),
    (2122, 8108, 256, 20943, -11590, 32635), (100, 200, 9000, 49152, -900, 65535),
    (34125, 44503, 326, 56303, 32423, 21705), (65404, 49700, 277, 21359, 64728, 55727),
    (4095, 4096, 65535, 32770, 32768, 32766), (29006, 44697, 14570, 32587, 34977, 56978),
    (0, 8190, 65535, 32768, 49150, 16381), (49901, 9490, 334, 45698, 31958, 2255),
    (8191, 8190, 257, 16381, 0, 49155), (7580, 840, 61853, 10592, -622, 25962),
    (18335, 20563, 294, 64745, 2415, 10893), (4095, 0, 65535, 16382, 32767, 16386),
    (3840, -4096, 1024, 0, -1092, 0), (12288, 163840, 10240, 35863, -2549, 3277),
    (131072, 65536, 65535, 16384, -5461, 3000), (131072, 262144, 65535, 49152, -5461, 0),
    (655360, 65536, 65535, 49152, -5461, -3000), (65536, 589824, 65535, 49152, -5461, 0),
    (2048, 53548, 1500, 1000, -3000, 2000), (270336, 73727, 65535, 45624, -8664, 28502),
]


def wreck(pose):
    """A crashed aircraft holds still, so its view is exactly this pose, with a red sky."""
    return f.State(*pose, speed=0, landed=0, crashed=1)


# Moving pictures: what is sent when, the state it starts from, buttons and number of pictures.
TURN = f.START._replace(east=9000, north=20000, height=3000, heading=60000, pitch=64000, roll=7000)
FLIGHTS = [
    ("nothing", f.START, f.Buttons(), 2),
    ("early", TURN, f.Buttons(left=True, down=True), 2),
    ("late", f.START, f.Buttons(right=True, up=True), 3),
    ("early", f.START._replace(north=5000, height=390, pitch=-1000), f.Buttons(), 2),
]


def random_pose(rng):
    turn = lambda: rng.randrange(65536)
    return (rng.randrange(-24576, 28672), rng.randrange(-32768, 163840), int(2 ** rng.uniform(8, 16)),
            turn(), rng.randrange(-8192, 4096), turn())


def state_bits(state):
    """Lowest bit of east first."""
    bits = place = 0
    for value, width in zip(state, WIDTHS):
        bits |= (value & (1 << width) - 1) << place
        place += width
    return bits


def report_bits(buttons, rng):
    """12 bits as the gamepad board sends them. The buttons that do nothing get noise."""
    wanted = buttons.start << 8 | buttons.up << 7 | buttons.down << 6 | buttons.left << 5 | buttons.right << 4
    return wanted | rng.randrange(1 << 12) & 0xE0F


def build():
    BUILD.mkdir(exist_ok=True)
    if GATES:
        pdk = os.environ["PDK"]
        cells = Path(os.environ["PDK_ROOT"], pdk, "libs.ref", f"{pdk[4:]}_stdcell", "verilog")
        sources = [*cells.glob("*_udp.v"), cells / f"{pdk[4:]}_stdcell.v", HERE / "gate_level_netlist.v"]
        flags = ["-DFUNCTIONAL", "-DSIM"]
    else:
        sources, flags = sorted(HERE.parent.glob("src/*.v")), []
        subprocess.run(["iverilog", "-g2012", "-o", BUILD / "steps.vvp", *sources, HERE / "steps.v"], check=True)
    subprocess.run(["iverilog", "-g2012", *flags, "-o", BUILD / "tb.vvp", *sources, HERE / "tb.v"], check=True)


def draw(state):
    colours = [RED_SKY if state.crashed else RGB[0]] + RGB[1:]
    return bytes(64 | colours[b] for b in g.render(state))


def view(job):
    number, (when, state, buttons, pictures) = job
    out = BUILD / f"{number}.bin"
    args = [f"+out={out.as_posix()}", f"+pictures={pictures}"]
    if when != "nothing":
        args.append(f"+report={0xFFF << 12 | report_bits(buttons, random.Random(number)):x}")
    if when == "early":
        args.append(f"+state={state_bits(state):x}")
    if when == "late":
        args.append("+late")
    log = subprocess.run(["vvp", BUILD / "tb.vvp", *args], capture_output=True, text=True, check=True).stdout
    assert "clocks per picture 420000" in log, log
    wanted, lean = b"", 0
    for i in range(pictures):
        state = f.fly(state, buttons if i or when == "early" else f.Buttons(), lean)
        lean = g.frame_setup(state).d.dx
        wanted += draw(state)
    drawn = out.read_bytes()
    assert len(drawn) == len(wanted), len(drawn)
    out.unlink()
    return when, state, sum(a != b for a, b in zip(drawn, wanted))


def random_state(rng):
    turn = lambda: rng.randrange(65536)
    if rng.randrange(2):
        height = rng.randrange(*rng.choice(((384, 1100), (1100, 65200), (65200, 65536))))
        return f.State(rng.randrange(1 << 20), rng.randrange(1 << 20), height, turn(), turn(), turn(),
                       rng.randrange(256), 0, rng.randrange(8) == 0)
    # Just above the runway or beside it, or already on it. Every other one is somewhere, or
    # tilted in a way, that would look right if one bit got lost.
    tilt = lambda limit: rng.choice((rng.randrange(-limit - 300, limit + 300), limit, limit - 1, -limit, -limit - 1))
    east, north, roll = rng.choice(((1 << 19, 0, 0), (0, 1 << 17, 0), (0, 1 << 18, 0), (0, 1 << 19, 0), (0, 0, 1 << 15),
                                    *[(0, 0, 0)] * 5))
    landed = rng.randrange(4) == 0
    return f.State(rng.randrange(-300, 4400) ^ east, rng.randrange(-300, 33 << 12) ^ north,
                   rng.randrange(257, 384) if landed else rng.randrange(384, 388), tilt(2000),
                   tilt(2048) if landed else rng.choice((-2048, -2049, -2112, -rng.randrange(1000))),
                   tilt(4096) ^ (0 if landed else roll), rng.randrange(256), landed, 0)


def moves(seed):
    """Single moves without pictures. Returns their number and how many went wrong."""
    rng = random.Random(seed)
    lines, wanted = [], []
    for _ in range(150):
        state = f.State(*(v & (1 << w) - 1 for v, w in zip(random_state(rng), WIDTHS)))
        lean = g.frame_setup(state).d.dx
        buttons = f.Buttons(*(rng.randrange(3) == 0 for _ in range(4)), rng.randrange(12) == 0)
        lines.append(f"{state_bits(state):x} {lean & 0x1FFF:x} {report_bits(buttons, rng):x}")
        wanted.append(state_bits(f.fly(state, buttons, lean)))
    source, out = BUILD / f"moves{seed}.txt", BUILD / f"moved{seed}.txt"
    source.write_text("\n".join(lines) + "\n")
    subprocess.run(["vvp", BUILD / "steps.vvp", f"+in={source.as_posix()}", f"+out={out.as_posix()}"],
                   check=True, capture_output=True)
    moved = [int(line, 16) for line in out.read_text().split()]
    assert len(moved) == len(wanted), len(moved)
    return len(wanted), sum(a != b for a, b in zip(moved, wanted))


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    rng = random.Random(count)
    still = [("early", wreck(p), f.Buttons(left=True), 1) for p in POSES + [random_pose(rng) for _ in range(count)]]
    jobs = FLIGHTS + still
    if GATES:                                   # thousands of cells make this many times slower
        jobs = [("nothing", f.START, f.Buttons(), 1), FLIGHTS[1], still[4]]
    build()
    failed = 0
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        if not GATES:
            results = list(pool.map(moves, range(8)))
            failed += sum(wrong for _, wrong in results)
            print(f"{sum(n for n, _ in results)} moves, {failed} wrong")
        for when, state, wrong in pool.map(view, enumerate(jobs)):
            failed += wrong > 0
            if wrong:
                print(f"{wrong} wrong pixels, {when}, last {state}")
    print(f"{len(jobs)} views, {failed} wrong in all")
    failure = '<failure message="chip and model differ"/>' if failed else ""
    (HERE / "results.xml").write_text(
        f'<testsuites><testsuite name="chip"><testcase name="all">{failure}</testcase></testsuite></testsuites>\n')
    sys.exit(failed > 0)
