"""Checks that chip.wasm draws whole flights exactly like flight.py and ground.py, and that
the pieces of every picture join up (see chip.cpp).

Run: python web/compare.py [number of flights]      Needs node, numpy and pillow.
"""
import json
import random
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import check  # noqa: E402
import flight as f  # noqa: E402
import ground as g  # noqa: E402
from preview import CRASHED, PALETTE, pilot  # noqa: E402

# Prints one line per picture: wrong registers, landed, crashed. Then the pixels go to a file.
NODE = """
const fs = require('fs'), [wasm, out, buttons] = process.argv.slice(1);
WebAssembly.instantiate(fs.readFileSync(wasm)).then(({instance: {exports: chip}}) => {
  const file = fs.openSync(out, 'w');
  chip.reset();
  for (const held of JSON.parse(buttons)) {
    const wrong = chip.picture(held & 31, held >> 5);
    console.log(wrong, chip.landed(), chip.crashed());
    if (held >> 5) fs.writeSync(file, new Uint8Array(chip.memory.buffer, chip.screen(), 640 * 480 * 4));
  }
});
"""


@lru_cache(None)
def lean_of(pitch, roll):
    return g.frame_setup(f.START._replace(pitch=pitch, roll=roll)).d.dx


def fly(seed):
    """One flight: every third lands, one dives until it crashes and starts again, and one
    is random. The third goes straight on instead, over square 16 and off the runway. Draws a few pictures in a row now and then, and all of them near the ground.
    Returns pictures, wrong pixels or flags, wrong registers, and what happened."""
    rng = random.Random(seed)
    state, lean, held, drawing = f.START, 0, f.Buttons(), 0
    states, sent, ends = [], [], set()
    for i in range(2300 if seed == 2 else 1200):
        if seed % 3 == 0:
            held = pilot(state)
        elif i % 25 == 0 and seed != 2:
            held = f.Buttons(*(rng.randrange(3) == 0 for _ in range(4)), state.crashed and rng.randrange(2) == 0)
            if seed % 3 == 1:
                held = held._replace(up=i % 200 < 50, down=False)
        state = f.fly(state, held, lean)
        lean = lean_of(state.pitch, state.roll)
        ends |= {name for name in ("landed", "crashed") if getattr(state, name)}
        moving = states and states[-1][0] != state
        drawing = 4 if rng.randrange(60) == 0 or moving and state.height < 420 and rng.randrange(9) == 0 else drawing - 1
        states.append((state, drawing > 0))
        sent.append(held.start << 4 | held.up << 3 | held.down << 2 | held.left << 1 | held.right | (drawing > 0) << 5)
    out = HERE / "build" / f"flight{seed}.bin"
    log = subprocess.run(["node", "-e", NODE, HERE / "chip.wasm", out, json.dumps(sent)],
                         capture_output=True, text=True, check=True).stdout.split("\n")
    pixels = np.memmap(out, np.uint8, "r").reshape(-1, g.HEIGHT, g.WIDTH, 4)
    wrong = joins = shown = 0
    for line, (state, drawn) in zip(log, states):
        differ, landed, crashed = map(int, line.split())
        joins += differ
        wrong += (landed, crashed) != (state.landed, state.crashed)
        if drawn:
            palette = np.array(CRASHED if state.crashed else PALETTE, np.uint8)
            wrong += int((pixels[shown, :, :, :3] != palette[check.by_division(state, g.frame_setup(state))]).any(axis=2).sum())
            shown += 1
    assert shown == len(pixels)
    del pixels
    out.unlink()
    return shown, wrong, joins, " and ".join(sorted(ends)) or "neither landed nor crashed"


if __name__ == "__main__":
    (HERE / "build").mkdir(exist_ok=True)
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    with ProcessPoolExecutor(6) as pool:
        flights = list(pool.map(fly, range(count)))
    for seed, (shown, wrong, joins, end) in enumerate(flights):
        print(f"flight {seed}: {shown} pictures, {wrong} wrong pixels or flags, {joins} wrong registers, {end}")
    sys.exit(any(wrong or joins for _, wrong, joins, _ in flights))
