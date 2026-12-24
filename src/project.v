// A banked checkerboard ground at 640 x 480, 60 pictures a second, with no processor,
// no picture memory and no program. Clock: 25.175 MHz.
//
// ui[0] pose data, ui[1] pose clock: 90 bits, east first, highest bit first, taken on
// each rising edge of ui[1]. Send them while the picture is being drawn, not in the
// gap between pictures (docs/info.md has the exact times). uo drives a Tiny VGA board.

`default_nettype none

module tt_um_macncheesetay_banked_ground (
    input  wire [7:0] ui_in,
    output reg  [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  // ---- pose --------------------------------------------------------------------------

  reg [12:0] east, north;               // 1/4096 of a square, repeating every 2 squares
  reg [15:0] height;                    // 1/4096 of a square, at least 256
  reg [15:0] heading, pitch, roll;      // 1/65536 of a turn
  reg [1:0] data;
  reg [2:0] shift;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      {east, north, height} <= {13'd0, 13'd0, 16'd4096};
      {heading, pitch, roll} <= {16'd3641, -16'sd1092, 16'd8192};
      data <= 2'b00;
      shift <= 3'b111;                  // so a clock that rests high is not an edge
    end else begin
      data <= {data[0], ui_in[0]};
      shift <= {shift[1:0], ui_in[1]};
      if (shift[2:1] == 2'b01)
        {east, north, height, heading, pitch, roll} <=
            {east[11:0], north, height, heading, pitch, roll, data[1]};
    end

  // ---- screen timing -------------------------------------------------------------------

  // Starts one line before the gap between pictures, so a pose sent straight after reset,
  // at up to 4 clocks a level, is in time for the first picture.
  reg [9:0] x, y;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      x <= 10'd0;
      y <= 10'd479;
    end else if (x != 10'd799) x <= x + 10'd1;
    else begin
      x <= 10'd0;
      y <= y == 10'd524 ? 10'd0 : y + 10'd1;
    end

  // ---- picture ---------------------------------------------------------------------------

  wire [12:0] d_dx;
  wire [16:0] e_dx, n_dx;
  wire [18:0] haze;
  wire [21:0] d_line;
  wire [25:0] e_line, n_line;
  wire show, sky, light;

  frame frame (
      .clk(clk), .rst_n(rst_n),
      .start_frame(x == 10'd0 && y == 10'd480),
      .start_line(x == 10'd0 && y < 10'd480),
      .east(east), .north(north), .height(height), .heading(heading), .pitch(pitch), .roll(roll),
      .d_dx(d_dx), .e_dx(e_dx), .n_dx(n_dx), .haze(haze),
      .d_line(d_line), .e_line(e_line), .n_line(n_line)
  );

  ground ground (
      .clk(clk), .rst_n(rst_n), .x(x), .row(y[1:0]),
      .d_dx(d_dx), .e_dx(e_dx), .n_dx(n_dx), .haze(haze),
      .d_line(d_line), .e_line(e_line), .n_line(n_line),
      .show(show), .sky(sky), .light(light)
  );

  // Two bits each of red, green and blue.
  wire [5:0] colour = !show ? {2'd2, 2'd3, 2'd3} :
      sky ? {2'd1, 2'd2, 2'd3} :
      light ? {2'd1, 2'd2, 2'd0} : {2'd0, 2'd1, 2'd0};
  wire [5:0] rgb = x < 10'd640 && y < 10'd480 ? colour : 6'd0;
  wire hsync = !(x >= 10'd656 && x < 10'd752);
  wire vsync = !(y >= 10'd490 && y < 10'd492);

  always @(posedge clk or negedge rst_n)
    if (!rst_n) uo_out <= 8'h88;          // black, both syncs idle
    else uo_out <= {hsync, rgb[0], rgb[2], rgb[4], vsync, rgb[1], rgb[3], rgb[5]};

  assign uio_out = 8'd0;
  assign uio_oe = 8'd0;
  wire _unused = &{ena, ui_in[7:2], uio_in, 1'b0};

endmodule
