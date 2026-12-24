## How it works

The chip draws a checkerboard ground seen from an aeroplane at any pitch, roll and heading. There is no processor, no program and no picture memory: each pixel is worked out as the screen needs it.

A pixel looks along a ray that meets the ground at `east = E / D` and `north = N / D`. `D`, `E` and `N` each grow by a fixed step from one pixel to the next. Dividing at every pixel would be too expensive, so the chip keeps the remainder of the last division. One pixel to the right adds a fixed amount to the remainder. If the remainder leaves the range 0 to `D`, the ray has crossed into the next square, so the colour flips and one `D` is added or taken away. Haze hides the distance, where one pixel could cross more than one square.

- `frame.v` turns the pose into starting values and steps in the gap between pictures, one bit per clock.
- `ground.v` finds the first clear pixel of each line and does two long divisions in the gap between lines, then follows the remainders along the line.
- `project.v` holds the pose and makes the VGA signals.

## How to test

Run the clock at 25.175 MHz and connect a Tiny VGA board. After reset the chip shows a fixed view banked 45 degrees to the right.

To change the view, send 90 bits on `ui[0]`, highest bit first, each taken on a rising edge of `ui[1]`. Hold each level for at least 3 clocks. Send them while the picture is being drawn, not in the gap between pictures.

| Order | Bits | Value | Unit |
|---|---|---|---|
| 1 | 13 | east | 1/4096 of a square |
| 2 | 13 | north | 1/4096 of a square |
| 3 | 16 | height, at least 256 | 1/4096 of a square |
| 4 | 16 | heading, clockwise from north | 1/65536 of a turn |
| 5 | 16 | pitch, nose up is positive | 1/65536 of a turn |
| 6 | 16 | roll, right wing down is positive | 1/65536 of a turn |

## External hardware

[Tiny VGA](https://github.com/mole99/tiny-vga) board on the output pins, and a VGA monitor.
