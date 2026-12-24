## How it works

The chip draws a runway on a checkerboard ground, seen from an aeroplane at any pitch, roll and heading. There is no processor, no program and no picture memory: each pixel is worked out as the screen needs it.

A pixel looks along a ray that meets the ground at `east = E / D` and `north = N / D`. `D`, `E` and `N` each grow by a fixed step from one pixel to the next. Dividing at every pixel would be too expensive, so the chip keeps the remainder of the last division. One pixel to the right adds a step to the remainder. When that carries the ray into the next square, the count of squares changes by one, one `D` is added or taken away, and the step changes by the step of `D`. Haze hides the distance, where one pixel could cross more than one square.

The count says which square each pixel shows. Odd and even squares get different greens, and the runway is one row of 32 squares. Four more places of `E / D` tell how far across it a pixel is, which gives the centre line and the eight bars at each end.

- `frame.v` turns the pose into starting values and steps in the gap between pictures, one bit per clock.
- `ground.v` finds the first clear pixel of each line and does two long divisions in the gap between lines, then follows the remainders along the line.
- `project.v` holds the pose and makes the VGA signals.

## How to test

Run the clock at 25.175 MHz and connect a Tiny VGA board. After reset the chip shows a fixed view of the runway, banked 35 degrees to the right.

To change the view, send 104 bits on `ui[0]`, highest bit first, each taken on a rising edge of `ui[1]`. Hold each level for at least 3 clocks, and change `ui[0]` only when `ui[1]` falls. The chip reads the pose in the gap between pictures, so it must hold still then: start at least 0.5 ms after vsync falls and finish within 16 ms of that edge.

| Order | Bits | Value | Unit |
|---|---|---|---|
| 1 | 20 | east | 1/4096 of a square |
| 2 | 20 | north | 1/4096 of a square |
| 3 | 16 | height, at least 256 | 1/4096 of a square |
| 4 | 16 | heading, clockwise from north | 1/65536 of a turn |
| 5 | 16 | pitch, nose up is positive | 1/65536 of a turn |
| 6 | 16 | roll, right wing down is positive | 1/65536 of a turn |

The world repeats every 256 squares. The runway is square 0 to the east and squares 0 to 31 to the north.

## External hardware

[Tiny VGA](https://github.com/mole99/tiny-vga) board on the output pins, and a VGA monitor.
