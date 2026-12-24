# Chip flight simulator

A flight simulator that is a chip. You fly with a gamepad and land on a runway, with full pitch, roll and heading at 640x480 and 60 pictures a second. There is no processor, no picture memory and no external memory.

![A turn onto the runway and a landing, flown with button presses and drawn by the reference model](flight.webp)

Try it on a computer first, with a gamepad or the arrow keys: `python play.py`. It flies the same whole-number model that the chip is checked against, and draws the same picture.

## Files

- `ground.py` is a whole-number Python model of the picture. The chip has to match it pixel for pixel.
- `flight.py` is the model of the flying: moving, turning, landing and crashing.
- `play.py` lets you fly the model on a computer.
- `check.py` checks the model against true division and an exact camera.
- `src/` is the chip in Verilog, for [Tiny Tapeout](https://tinytapeout.com), 2x2 tiles.
- `test/compare.py` simulates the chip, plays the gamepad, and compares every movement and every pixel with the model.
- `preview.py` draws `flight.webp` and `stills.png` from the model.

[How it works, and how to fly it](docs/info.md)

## Run the checks

    python check.py
    python test/compare.py

The first needs numpy. The second needs Icarus Verilog on the path. `play.py` needs numpy, pillow and pygame.

## Earlier work

[a1k0n's TT08 demo](https://github.com/a1k0n/tt08-vgademo) draws a level plane with one division per line. [Explorer](https://github.com/sylefeb/tt07-explorer) by Sylvain Lefebvre flies over voxel terrain in pure logic, with an external memory chip. [First Person Driving Game](https://github.com/Yamin-D/tt-first-person-driving-game) draws a road at 640x480 with one division per line and checks it against a bit-exact model.
