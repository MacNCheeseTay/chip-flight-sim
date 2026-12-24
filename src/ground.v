// Draws the ground, haze and sky for one line after another. Matches line_setup, split,
// advance and scan_line in ground.py.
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
    output wire               show,         // for pixel x: colour or sky, not haze
    output wire               sky,
    output wire               light
);

  // ---- order of work in the gap: 4 phases of 28 clocks -------------------------------
  // phase 0: find the first clear pixel, and E there      phase 1: divide E by D
  // phase 2: the same for N                               phase 3: divide N by D

  reg       busy;
  reg [1:0] phase;
  reg [4:0] n;                  // 0: signs, 1 to 26: one bit each from the top, 27: finish

  wire finding = busy && !phase[0];
  wire dividing = busy && phase[0];
  wire signs = n == 5'd0;
  wire finish = n == 5'd27;
  wire bits = !signs && !finish;
  wire [4:0] place = 5'd26 - n;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      busy <= 1'b0;
      phase <= 2'd0;
      n <= 5'd0;
    end else if (!busy) busy <= x == 10'd640;
    else begin
      n <= finish ? 5'd0 : n + 5'd1;
      if (finish) phase <= phase + 2'd1;
      if (finish && phase == 2'd3) busy <= 1'b0;
    end

  // ---- D ------------------------------------------------------------------------------

  // Long division of (D - haze) at the left edge by the step of D. Its quotient is minus
  // the number of pixels to skip, and its remainder is D - haze at the first clear pixel.
  // Each quotient bit also takes one step of E or N off `value`, so that ends up right too.
  // If the left edge is already clear, nothing is taken off.
  reg signed [21:0] d;
  reg signed [25:0] value;

  wire signed [21:0] above_haze = (busy ? d_line : d) - $signed({3'b0, haze});
  wire hazy = above_haze[21];

  reg signed [21:0] d_keep, d_other;
  always @* begin
    d_keep = d;
    d_other = 22'sd0;
    if (!busy) d_other = d_dx;
    else if (finding)
      if (signs) begin
        d_keep = {22{hazy}};
        d_other = hazy ? d_dx : 22'sd0;
      end else if (finish) d_other = {3'b0, haze};
      else begin
        d_keep = {d[20:0], above_haze[place > 5'd21 ? 5'd21 : place]};
        d_other = -d_dx;
      end
  end
  wire signed [21:0] d_next = d_keep + d_other;
  wire skip = finding && hazy && (signs || bits && !d_next[21]);

  wire signed [16:0] step = phase[1] ? n_dx : e_dx;
  wire signed [25:0] line_value = phase[1] ? n_line : e_line;
  wire line_bit = line_value[signs ? 5'd25 : place];
  wire signed [25:0] value_keep = signs ? {26{line_bit}} : {value[24:0], line_bit};
  wire signed [25:0] value_step = signs ? step : -step;

  always @(posedge clk)
    if (busy) begin
      if (finish && phase == 2'd3) d <= d_line;
      else if (finding) d <= bits && !skip ? d_keep : d_next;
      if (finding && !finish) value <= skip ? value_keep + value_step : value_keep;
      if (dividing && bits) value <= {value[24:0], 1'b0};
    end else if (x < 10'd640) d <= d_next;

  // ---- E / D and N / D -------------------------------------------------------------------

  wire step_bit = step[place > 5'd16 ? 5'd16 : place];
  wire along = !busy && x < 10'd640 && !hazy;
  wire e_odd, n_odd;

  quotient e_quotient (clk, dividing && !phase[1] && !finish, along, signs, value[25], step_bit, d_next, d_dx, e_odd);
  quotient n_quotient (clk, dividing && phase[1] && !finish, along, signs, value[25], step_bit, d_next, d_dx, n_odd);

  // ---- colour ------------------------------------------------------------------------------

  // Haze thins out in a 4 by 4 dither pattern, over D from haze to twice haze on the
  // ground, and from 0 to -haze in the sky.
  wire [3:0] pattern = {x[0] ^ row[0], row[0], x[1] ^ row[1], row[1]};
  wire [18:0] threshold = haze[18:4] * pattern;
  wire signed [21:0] distance = sky ? ~d : above_haze;

  assign sky = d[21];
  assign show = distance >= $signed({3'b0, threshold});
  assign light = e_odd ^ n_odd;

endmodule


// Keeps value / d as a remainder and an odd/even bit while both change in fixed steps.
module quotient (
    input  wire               clk,
    input  wire               divide,       // long division, one bit per clock
    input  wire               along,        // one pixel to the right
    input  wire               signs,        // first clock of a division
    input  wire               value_bit,
    input  wire               step_bit,
    input  wire signed [21:0] d,            // for the pixel being moved to
    input  wire signed [12:0] d_step,
    output reg                odd
);

  reg [20:0] remainder;
  reg signed [18:0] step;                   // change of the remainder per pixel

  // Both uses end the same way: if the remainder has left 0 to d, bring it back by one d.
  wire signed [22:0] along_row = $signed({2'b0, remainder}) + step;
  wire signed [22:0] moved = !divide ? along_row : signs ? {23{value_bit}} : {1'b0, remainder, value_bit};
  wire signed [18:0] step_moved = !divide ? step : signs ? {19{step_bit}} : {step[17:0], step_bit};

  wire minus = moved[22];
  wire signed [22:0] corrected = minus ? moved + d : moved - d;
  wire crossed = minus || !corrected[22];

  always @(posedge clk)
    if (divide || along) begin
      remainder <= crossed ? corrected[20:0] : moved[20:0];
      step <= !crossed ? step_moved : minus ? step_moved + d_step : step_moved - d_step;
      odd <= (odd && !divide) ^ crossed;
    end

endmodule
