# Banked ground

The first stage of a flight simulator built as a chip: a 3D ground with full pitch, roll and heading at 640x480 and 60 pictures a second, with no processor, no picture memory and no external memory.

![Descending S-turn, drawn by the reference model](flight.webp)

This stage is only the ground. There is no runway and there are no controls yet. The pose is sent in over two pins.

## Files

- `ground.py` is a whole-number Python model of the picture. The chip has to match it pixel for pixel.
- `check.py` checks the model against true division and an exact camera.
- `src/` is the chip in Verilog, for [Tiny Tapeout](https://tinytapeout.com), 2x2 tiles.
- `test/compare.py` simulates the chip, reads its VGA signal and compares every pixel with the model.
- `preview.py` draws `flight.webp` and `stills.png` from the model.

[How it works, and how to send a pose](docs/info.md)

## Run the checks

    python check.py
    python test/compare.py

The first needs numpy. The second needs Icarus Verilog on the path.

## Earlier work

[a1k0n's TT08 demo](https://github.com/a1k0n/tt08-vgademo) draws a level plane with one division per line. [Explorer](https://github.com/sylefeb/tt07-explorer) by Sylvain Lefebvre flies over voxel terrain in pure logic, with an external memory chip. [First Person Driving Game](https://github.com/Yamin-D/tt-first-person-driving-game) draws a road at 640x480 with one division per line and checks it against a bit-exact model.
