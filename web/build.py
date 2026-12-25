"""Turns the finished layout into chip.wasm and map.json, which the web page uses.

Run: python web/build.py [layout]     Reads netlist.v, the .v file that the gds workflow
leaves in tt_submission. The layout is the .def file in runs/wokwi/final/def of its GDS_logs,
and only needed for a new map. Also needs verilator_bin (5.055 was used) with VERILATOR_ROOT,
a clang that knows wasm32 (CLANG, or on the path) with wasm-ld beside it, and the cell
library in PDK_ROOT and PDK, as in test/compare.py.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
TOP = "tt_um_macncheesetay_banked_ground"
DOT = "__DOT__"

# Names that the netlist gives to registers of another module, with the bit they start at.
STATE = {"east": 0, "flight.east": 0, "flight.north": 20, "flight.height": 40, "flight.pitch": 72, "flight.roll": 88}
SAME = {"ground.x": "x", "crashed": "flight.crashed", "flight.n": "frame.n", "flight.pass": "frame.pass",
        "frame.round_minus": "frame.up", "ground.e_count": "ground.e_quotient.count",
        "ground.n_count": "ground.n_quotient.count",
        **{name: f"frame.{name}" for name in ("d_dx", "e_dx", "n_dx", "haze", "d_line", "e_line", "n_line")}}
# The cells only reset to 0, so a register that starts at 1 is kept upside down, and Yosys
# gives it a number for a name. These are _0023_ to _0047_. If the design changes, so may
# this list. compare.py finds most mistakes in it, but two high bits of north the wrong way
# round (flight.state[37] to [39]) only show far beyond the runway.
UPSIDE_DOWN = dict(enumerate("""
    y[6] y[2] y[3] y[0] y[8] y[1] y[4] y[7] flight.state[11] flight.state[109] ground.place[4]
    ground.place[3] ground.place[1] flight.clock[1] flight.state[35] flight.state[36] flight.state[37]
    flight.state[38] flight.state[39] flight.state[53] flight.clock[2] flight.clock[0] flight.state[111]
    uo_out[3] uo_out[7]""".split(), 23))


def cell_functions(library):
    """The output pin of every cell, and its logic function."""
    cells, cell, pin = {}, "", ""
    for line in library.read_text().splitlines():
        if m := re.match(r'\s*cell\s*\(\s*"?(\w+)', line):
            cell = m[1]
        elif m := re.match(r'\s*pin\s*\(\s*"?(\w+)', line):
            pin = m[1]
        elif m := re.match(r'\s*function\s*:\s*"([^"]*)"', line):
            cells[cell] = pin, m[1]
    return cells


def translate(netlist, cells):
    """C that runs every gate once, in an order where inputs come first. A V holds one bit
    of many chips. Also C that loads one of them from the registers of the source."""
    flops, driver, same = [], {}, {}
    for cell, body in re.findall(r"^\s*(sg13cmos5l_\w+)\s+\S+\s*\((.*?)\);", netlist, re.S | re.M):
        pins = dict(re.findall(r"\.(\w+)\s*\(\s*\\?([^()\s]*)\s*\)", body))
        if "_dfrbpq_" in cell:
            flops.append(pins)
        elif cell in cells and pins.get(cells[cell][0]):       # some only load the clock
            out, function = cells[cell]
            if function == "A":                         # a buffer or a delay
                same[pins[out]] = pins["A"]
            else:
                driver[pins[out]] = function, pins

    def source(net):
        while net in same:
            net = same[net]
        return net

    assert {source(f["CLK"]) for f in flops} == {"clk"} and {source(f["RESET_B"]) for f in flops} == {"rst_n"}
    names = {source(f["Q"]): f"q{i}" for i, f in enumerate(flops)}
    names |= {f"ui_in[{i}]": f"ui_in{i}" for i in (4, 5, 6)}
    gates = []

    def visit(net):
        net = source(net)
        if net not in names:
            function, pins = driver[net]
            for pin in re.findall(r"[A-Z]\w*", function):
                visit(pins[pin])
            names[net] = f"g{len(gates)}"
            c = function.translate(str.maketrans("!*+", "~&|"))
            gates.append(f"V {names[net]} = " + re.sub(r"[A-Z]\w*", lambda m: names[source(pins[m[0]])], c) + ";")

    for f in flops:
        visit(f["D"])

    loads, uo_out = [], {}
    for i, f in enumerate(flops):
        name = source(f["Q"])
        number = re.fullmatch(r"_(\d+)_", name)
        if number:
            name = UPSIDE_DOWN[int(number[1])]
        register, _, bit = name.rstrip("]").partition("[")
        bit = int(bit or 0) + STATE.get(register, 0)
        if register in STATE:
            register = "flight.state"
        path = SAME.get(register, register)
        value = "c->" + (f"__VprimaryPorts.{path}" if path == "uo_out" else TOP + DOT + path.replace(".", DOT))
        if register == "uo_out":
            uo_out[bit] = i
        if register == "flight.state":
            value, bit = f"{value}[{bit // 32}]", bit % 32
        loads.append(f"put({i}, chip, {'~' if number else ''}({value} >> {bit}));")
    return "\n".join([
        f"enum {{ FLOPS = {len(flops)}, GATES = {len(gates)} }};",
        f"static const int uo_out[8] = {{{', '.join(str(uo_out[bit]) for bit in range(8))}}};",
        "static V s[FLOPS];",
        "static inline void gates(V ui_in4, V ui_in5, V ui_in6) {",
        *(f"V q{i} = s[{i}];" for i in range(len(flops))), *gates,
        *(f"s[{i}] = {names[source(f['D'])]};" for i, f in enumerate(flops)), "}",
        "static inline void put(int flop, int chip, uint32_t bit) {",
        "  ((uint8_t *)&s[flop])[chip >> 3] |= (bit & 1) << (chip & 7);", "}",
        "static void load(int chip, const Root *c) {", *loads, "}", ""])


def places(layout, netlist):
    """Where every cell is: column, row and width in the grid of the chip. Registers come
    first, in the order of `translate`, with the part of the chip they belong to."""
    width, height = map(int, re.search(r"DIEAREA \( 0 0 \) \( (\d+) (\d+) \)", layout).groups())
    rows, cells = {}, {}
    for name, cell, x, y in re.findall(r"^\s*- (\S+) (sg13cmos5l_\w+) .*?\( (\d+) (\d+) \)", layout, re.M):
        rows.setdefault(int(y) // 3780, []).append((int(x) // 480, name))
        cells[name] = cell
    place = {}
    for row, line in rows.items():                      # no gaps, up to 6 columns from the edge
        line = sorted(line) + [(width // 480 - 6, "")]
        for (x, name), (end, _) in zip(line, line[1:]):
            place[name] = [x, row, end - x]
    registers = []
    for name, net in re.findall(r"sg13cmos5l_dfrbpq_\w+\s+(\S+)\s*\(.*?\.Q\(\s*\\?([^()\s]+)", netlist, re.S):
        number = re.fullmatch(r"_(\d+)_", net)
        net = UPSIDE_DOWN[int(number[1])] if number else net
        path = SAME.get(net.partition("[")[0], net)
        part = path.split(".")[0] if "." in path else "flight" if net.startswith("east") else "screen"
        registers.append(place[name] + [("ground", "frame", "flight", "screen").index(part)])
    filler = "_dfrbpq_", "_fill_", "_decap_", "_antenna"
    others = [place[name] for name, cell in cells.items() if not any(word in cell for word in filler)]
    return {"width": width // 480, "height": height // 3780, "registers": registers, "others": others}


def run(*command, **options):
    subprocess.run([str(part) for part in command], check=True, **options)


def main():
    netlist = (HERE / "netlist.v").read_text()
    pdk = os.environ["PDK"]
    library, = Path(os.environ["PDK_ROOT"], pdk, "libs.ref", f"{pdk[4:]}_stdcell", "lib").glob("*_typ_1p20V_25C.lib")
    BUILD.mkdir(exist_ok=True)
    (BUILD / "gates.inc").write_text(translate(netlist, cell_functions(library)))
    if len(sys.argv) > 1:
        layout = places(Path(sys.argv[1]).read_text(), netlist)
        (HERE / "map.json").write_text(json.dumps(layout, separators=(",", ":")))

    # Verilator writes a class around the code; only the function for one clock is needed.
    run("verilator_bin", "--cc", "-O3", "--x-assign", "fast", "--x-initial", "fast", "--flatten", "-Wno-fatal", "-Wno-lint", "--prefix", "Chip",
        "--top-module", TOP, "--Mdir", BUILD, *sorted(HERE.parent.glob("src/*.v")))
    parts = "Chip__ConstPool__0__Slow.cpp", "Chip___024root__0.cpp", "Chip___024root__0__Slow.cpp"
    code = "\n".join((BUILD / part).read_text() for part in parts).replace('#include "Chip__pch.h"', "")
    (BUILD / "source.inc").write_text(code.replace("\nvoid Chip___024root___nba", "\ninline void Chip___024root___nba"))

    clang = shutil.which(os.environ.get("CLANG", "clang"))
    run(clang, "--target=wasm32", "-O3", "-msimd128", "-mbulk-memory", "-std=c++20", "-nostdlib", "-fno-exceptions",
        "-fno-rtti", "-w", "-I", HERE, "-I", BUILD, "-c", HERE / "chip.cpp", "-o", BUILD / "chip.o")
    run(shutil.which("wasm-ld", path=Path(clang).parent), "--no-entry", "--strip-all", BUILD / "chip.o", "-o", HERE / "chip.wasm")
    print((HERE / "chip.wasm").stat().st_size, "bytes")


if __name__ == "__main__":
    main()
