// Draws the ground, runway, haze and sky for one line after another. Matches line_setup,
// split, advance, ground_colour and scan_line in ground.py.
//
// In the gap before a line it finds the first pixel of clear ground and does two long
// divisions there. Along the line it only adds, compares and corrects.

`default_nettype none

module ground (
    input  wire               clk,
    input  wire               rst_n,
    input  wire        [ 9:0] x,
    input  wire        [ 1:0] row,          // low bits of the line number
    input  wire signed [12:0] d_dx,
    input  wire signed [16:0] e_dx,
    input  wire signed [16:0] n_dx,
    input  wire        [18:0] haze,
    input  wire signed [21:0] d_line,
    input  wire signed [25:0] e_line,
    input  wire signed [25:0] n_line,
    input  wire        [ 6:0] east,         // position in steps of 2 squares
    input  wire        [ 6:0] north,
    output wire               show,         // for pixel x: colour or sky, not haze
    output wire               sky,
    output wire               light,
    output wire               runway,
    output wire               white
);

  // ---- order of work in the gap: 5 phases of 29 clocks, ending at the last clock ---------
  // phase 0: find the first clear pixel, and E there      phase 1: divide E by D
  // phase 2: the same for N                               phase 3: divide N by D
  // phase 4: load D at the left edge, as phase 0 does when there is nothing to skip

  reg       busy;
  reg [2:0] phase;
  reg [4:0] place;              // 26: signs, 25 to 0: that bit, then 31: fix, 30: add haze

  wire finding = busy && !phase[0];
  wire dividing = busy && phase[0];
  wire bits = !(place[4] && place[3] && place[1]);
  wire signs = !bits && !place[2];
  wire fix = !bits && place[2] && place[0];
  wire add_haze = !bits && place[2] && !place[0];

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      busy <= 1'b0;
      phase <= 3'd0;
      place <= 5'd26;
    end else if (!busy) busy <= x == 10'd654;
    else begin
      place <= add_haze ? 5'd26 : place - 5'd1;
      if (add_haze) phase <= phase[2] ? 3'd0 : phase + 3'd1;
      if (add_haze && phase[2]) busy <= 1'b0;
    end

  // ---- D ------------------------------------------------------------------------------

  // Long division of (D - haze) at the left edge by the step of D. Its quotient is minus
  // the number of pixels to skip, and its remainder is D - haze at the first clear pixel.
  // Each clock adds a step if the remainder so far is negative and takes one away if not,
  // and does the same to E or N in `value`, so that ends up right too.
  // If the left edge is already clear, nothing is taken off.
  reg signed [21:0] d;
  reg signed [25:0] value;

  wire signed [21:0] above_haze = (busy ? d_line : d) - $signed({3'b0, haze});
  wire hazy = above_haze[21];
  wire skip = finding && !phase[2] && hazy && (bits || fix && d[21]);
  wire minus = skip && !d[21];

  reg signed [21:0] d_keep, d_other;
  always @* begin
    d_keep = d;
    if (finding && signs) d_keep = {22{hazy}};
    if (finding && bits) d_keep = {d[20:0], above_haze[place > 5'd21 ? 5'd21 : place]};
    d_other = 22'sd0;
    if (!busy || skip) d_other = d_dx ^ $signed({13{minus}});
    if (finding && add_haze) d_other = {3'b0, haze};
  end
  wire signed [21:0] d_next = d_keep + d_other + minus;

  wire signed [16:0] step = phase[1] ? n_dx : e_dx;
  wire signed [25:0] line_value = phase[1] ? n_line : e_line;
  wire value_bit = line_value[place > 5'd25 ? 5'd25 : place];

  reg signed [25:0] value_keep;
  always @* begin
    value_keep = value;
    if (finding && signs) value_keep = {26{value_bit}};
    if (bits) value_keep = {value[24:0], value_bit};
  end
  wire signed [25:0] value_other = skip ? step ^ $signed({17{minus}}) : 26'sd0;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      d <= 22'sd0;
      value <= 26'sd0;
    end else begin
      d <= d_next;
      value <= value_keep + value_other + minus;
    end

  // ---- 2E / D and 2N / D -----------------------------------------------------------------

  // Counts half squares: the last clock of a division (`fix`) brings in a zero after the
  // bits of E. A pixel still crosses at most one, because the haze keeps it below 0.44 of a
  // square, and `step` stays below 259,100 of the 262,143 that fit.
  wire step_bit = !fix && step[place > 5'd16 ? 5'd16 : place];
  wire divide = dividing && !add_haze;
  wire along = !busy && !hazy;
  wire signed [21:0] e_remainder, n_remainder;
  wire [8:0] e_count, n_count;

  quotient e_quotient (clk, rst_n, divide && !phase[1], along, signs, !fix && value[25], step_bit, d_next, d_dx, e_remainder, e_count);
  quotient n_quotient (clk, rst_n, divide && phase[1], along, signs, !fix && value[25], step_bit, d_next, d_dx, n_remainder, n_count);

  // The square that pixel x shows, counted from the start of the runway.
  wire [7:0] e_square, n_square;
  wire e_half, n_half;
  assign {e_square, e_half} = e_count + {east, 2'b0} - {8'd0, e_remainder[21]};
  assign {n_square, n_half} = n_count + {north, 2'b0} - {8'd0, n_remainder[21]};

  // ---- runway ------------------------------------------------------------------------------

  // Which sixteenth of the runway's width this is: the half, then three more places.
  function [2:0] eighth(input signed [21:0] remainder, input signed [21:0] d);
    reg signed [21:0] left;
    integer i;
    begin
      left = remainder;
      for (i = 2; i >= 0; i = i - 1) begin
        left = {left[20:0], 1'b0} + (left[21] ? d : ~d) + {21'd0, !left[21]};
        eighth[i] = !left[21];
      end
    end
  endfunction
  wire [3:0] part = {e_half, eighth(e_remainder, d)};

  // Eight bars on the first and last square, the same from both sides. Between them the
  // centre line, one square on and one off.
  wire bars = n_square[4:0] == 5'd0 || n_square[4:0] == 5'd31;
  assign runway = e_square == 8'd0 && n_square[7:5] == 3'd0;
  wire _unused = &{n_remainder[20:0], n_half, 1'b0};
  assign white = bars ? part[3] == part[0] : !n_square[0] && (part == 4'd7 || part == 4'd8);

  // ---- colour ------------------------------------------------------------------------------

  // Haze thins out in a 4 by 4 dither pattern, over D from haze to twice haze on the
  // ground, and from 0 to -haze in the sky.
  wire [3:0] pattern = {x[0] ^ row[0], row[0], x[1] ^ row[1], row[1]};
  wire [18:0] threshold = haze[18:4] * pattern;
  wire signed [21:0] distance = sky ? ~d : above_haze;

  assign sky = d[21];
  assign show = distance >= $signed({3'b0, threshold});
  assign light = e_square[0] ^ n_square[0];

endmodule


// Keeps value / d as a remainder between -d and d while both change in fixed steps. Every
// clock adds or takes away one d, so the quotient is always odd after a division and
// changes by one per pixel. Rounded down, it is one less if the remainder is negative.
// `count` is the quotient modulo 512.
module quotient (
    input  wire               clk,
    input  wire               rst_n,
    input  wire               divide,       // long division, one bit per clock
    input  wire               along,        // one pixel to the right
    input  wire               signs,        // first clock of a division
    input  wire               value_bit,
    input  wire               step_bit,
    input  wire signed [21:0] d,            // for the pixel being moved to
    input  wire signed [12:0] d_step,
    output reg signed  [21:0] remainder,
    output reg         [ 8:0] count
);

  reg signed [18:0] step;                   // change of the remainder per pixel

  wire signed [22:0] along_row = remainder + step;
  wire signed [22:0] moved = !divide ? along_row : signs ? {23{value_bit}} : {remainder, value_bit};
  wire signed [18:0] step_moved = !divide ? step : {step[17:0], step_bit};

  // Take one d away, or add one if the remainder is negative. Taking away is adding the
  // complement and one.
  wire minus = !moved[22];
  wire signed [21:0] d_other = d ^ {22{minus}};
  wire signed [18:0] step_other = {{6{d_step[12]}}, d_step} ^ {19{minus}};

  // Reset only matters in simulation: a division shifts out whatever was there before.
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      remainder <= 22'sd0;
      step <= 19'sd0;
      count <= 9'd0;
    end else if (divide || along) begin
      remainder <= moved[21:0] + d_other + minus;
      step <= step_moved + step_other + minus;
      // Each d taken away is one more, each d added one less: 2 * count + 1 or - 1 while
      // dividing, count + 1 or - 1 along the line.
      count <= divide ? {count[7:1], minus, 1'b1} : minus ? count + 9'd1 : count - 9'd1;
    end

endmodule
