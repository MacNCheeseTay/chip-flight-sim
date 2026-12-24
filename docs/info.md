## How it works

You fly an aeroplane with a gamepad and land it on a runway. The chip draws the view from the cockpit at any pitch, roll and heading. There is no processor, no program and no picture memory: each pixel is worked out as the screen needs it.

A pixel looks along a ray that meets the ground at `east = E / D` and `north = N / D`. `D`, `E` and `N` each grow by a fixed step from one pixel to the next. Dividing at every pixel would be too expensive, so the chip keeps the remainder of the last division. One pixel to the right adds a step to the remainder. When that carries the ray into the next square, the count of squares changes by one, one `D` is added or taken away, and the step changes by the step of `D`. Haze hides the distance, where one pixel could cross more than one square.

The count says which square each pixel shows. Odd and even squares get different greens, and the runway is one row of 32 squares. Four more places of `E / D` tell how far across it a pixel is, which gives the centre line and the eight bars at each end.

Between two pictures the aircraft moves. Its position, angles and speed are one chain of 112 bits, which turns one full circle past a single adder. Each word picks up its change on the way: the direction of the nose times the speed for the position and height, a sixteenth of the sine of the bank for the heading, and the buttons for pitch and roll.

- `flight.v` reads the gamepad, moves the aircraft and decides whether it has landed or crashed.
- `frame.v` turns the state of the aircraft into starting values and steps in the gap between pictures, one bit per clock.
- `ground.v` finds the first clear pixel of each line and does two long divisions in the gap between lines, then follows the remainders along the line.
- `project.v` makes the VGA signals.

## How to test

Connect a Tiny VGA board to the outputs and a gamepad board to the inputs, and run the clock at 25.175 MHz. On the Tiny Tapeout demo board, turn all input switches off and let the gamepad board drive the inputs. Set the mode first, because changing it stops the clock:

```python
from ttboard.mode import RPMode
tt.mode = RPMode.ASIC_MANUAL_INPUTS
tt.shuttle.tt_um_macncheesetay_banked_ground.enable()
```

These steps come from the demo board's firmware and have not been tried on a board yet.

After reset you are 8 squares before the runway, 2 squares high and in line with it.

| Button | Effect |
|---|---|
| left, right | bank, and so turn |
| down | nose up |
| up | nose down |
| start | back to the beginning |

There is no throttle: the speed is fixed. Hold up for a quarter of a second to put the nose 5 degrees down, and wait. With the nose level you stay at the same height and never come down. You land if you touch the runway with the nose within 11 degrees of level and the wings within 22 degrees, and then roll to a stop. Anywhere else, or steeper, you crash: the sky turns red until you press start.

### Setting the state

For tests, 114 bits can be put straight into the aircraft. With `ui[4]` high, send them on `ui[6]`, lowest bit of each value first, each taken on a rising edge of `ui[5]`. Hold each level for at least 3 clocks. Send them while a picture is being drawn, which spoils that one picture: the chip uses the state from line 480 to line 509.

| Order | Bits | Value | Unit |
|---|---|---|---|
| 1 | 20 | east | 1/4096 of a square |
| 2 | 20 | north | 1/4096 of a square |
| 3 | 16 | height, at least 384, or 256 if landed or crashed | 1/4096 of a square |
| 4 | 16 | heading, clockwise from north | 1/65536 of a turn |
| 5 | 16 | pitch, nose up is positive | 1/65536 of a turn |
| 6 | 16 | roll, right wing down is positive | 1/65536 of a turn |
| 7 | 8 | speed | 1/8192 of a square a picture |
| 8 | 1 | landed, only with the nose and wings nearly level | |
| 9 | 1 | crashed, which holds everything still | |

The world repeats every 256 squares. The runway is square 0 to the east and squares 0 to 31 to the north.

## External hardware

- [Tiny VGA](https://github.com/mole99/tiny-vga) board on the output pins, and a VGA monitor.
- [Gamepad PMOD](https://github.com/psychogenic/gamepad-pmod) on the input pins, with one SNES gamepad, in either socket.
