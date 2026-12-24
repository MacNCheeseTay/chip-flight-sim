// A flight simulator at 640 x 480, 60 pictures a second, with no processor, no picture
// memory and no program. Clock: 25.175 MHz.
//
// ui[4] latch, ui[5] clock and ui[6] data of a gamepad board. With ui[7] high the same
// clock and data pins set the state of the aircraft instead (docs/info.md has the order).
// uo drives a Tiny VGA board.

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

  // ---- screen timing -------------------------------------------------------------------

  // Starts one line before the gap between pictures, so a state sent straight after reset,
  // at 3 clocks a level, is in time for the first picture.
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

  wire start_frame = x == 10'd0 && y == 10'd480;
  // The world repeats every 256 squares. The runway is square 0 to the east and squares 0
  // to 31 to the north.
  wire [111:0] state;
  wire [19:0] east = state[19:0];       // 1/4096 of a square
  wire [19:0] north = state[39:20];
  wire crashed, flying, movement;
  wire [5:0] pass;
  wire [4:0] n;

  flight flight (
      .clk(clk), .rst_n(rst_n),
      .pad_latch(ui_in[4]), .pad_clock(ui_in[5]), .pad_data(ui_in[6]), .load(ui_in[7]),
      .start_frame(start_frame), .flying(flying), .pass(pass[2:0]), .n(n), .movement(movement),
      .state(state), .crashed(crashed)
  );

  wire [12:0] d_dx;
  wire [16:0] e_dx, n_dx;
  wire [18:0] haze;
  wire [21:0] d_line;
  wire [25:0] e_line, n_line;
  wire show, sky, light, runway, white;

  frame frame (
      .clk(clk), .rst_n(rst_n),
      .start_frame(start_frame),
      .start_line(x == 10'd0 && y < 10'd480),
      .east(east[12:0]), .north(north[12:0]), .height(state[55:40]),
      .heading(state[71:56]), .pitch(state[87:72]), .roll(state[103:88]), .speed(state[111:104]),
      .flying(flying), .pass(pass), .n(n), .movement(movement),
      .d_dx(d_dx), .e_dx(e_dx), .n_dx(n_dx), .haze(haze),
      .d_line(d_line), .e_line(e_line), .n_line(n_line)
  );

  ground ground (
      .clk(clk), .rst_n(rst_n), .x(x), .row(y[1:0]),
      .d_dx(d_dx), .e_dx(e_dx), .n_dx(n_dx), .haze(haze),
      .d_line(d_line), .e_line(e_line), .n_line(n_line), .east(east[19:13]), .north(north[19:13]),
      .show(show), .sky(sky), .light(light), .runway(runway), .white(white)
  );

  // Two bits each of red, green and blue.
  wire [5:0] colour = !show ? {2'd2, 2'd3, 2'd3} :
      sky ? (crashed ? {2'd3, 2'd1, 2'd1} : {2'd1, 2'd2, 2'd3}) :
      runway ? {6{white}} | {2'd1, 2'd1, 2'd1} :
      light ? {2'd1, 2'd2, 2'd0} : {2'd0, 2'd1, 2'd0};
  wire [5:0] rgb = x < 10'd640 && y < 10'd480 ? colour : 6'd0;
  wire hsync = !(x >= 10'd656 && x < 10'd752);
  wire vsync = !(y >= 10'd490 && y < 10'd492);

  always @(posedge clk or negedge rst_n)
    if (!rst_n) uo_out <= 8'h88;          // black, both syncs idle
    else uo_out <= {hsync, rgb[0], rgb[2], rgb[4], vsync, rgb[1], rgb[3], rgb[5]};

  assign uio_out = 8'd0;
  assign uio_oe = 8'd0;
  wire _unused = &{ena, ui_in[3:0], uio_in, pass[5:3], 1'b0};

endmodule
