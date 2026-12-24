// Reads the gamepad, and moves the aircraft in the gap between pictures. Matches fly in
// flight.py.
//
// The gamepad board sends 12 bits for each gamepad, then a pulse on the latch pin, and may
// do so at any time. The state of the aircraft is a chain of 112 bits and two flags. To
// move, the chain turns one full circle, lowest bit first, and every word in it meets one
// adder on the way.

`default_nettype none

module flight (
    input  wire         clk,
    input  wire         rst_n,
    input  wire         pad_latch,
    input  wire         pad_clock,
    input  wire         pad_data,
    input  wire         load,           // the pad's bits go into the state, not the buttons
    input  wire         start_frame,    // one clock: the buttons now hold still until done
    input  wire         flying,         // turn the chain
    input  wire [  2:0] pass,           // the word that meets the adder
    input  wire [  4:0] n,              // bit number within the pass
    input  wire         movement,       // its change, with bit 0 at n = 6
    output reg  [111:0] state,          // roll and speed at the top, east at the bottom
    output reg          crashed
);

  reg landed;

  wire [19:0] east = state[19:0];
  wire [19:0] north = state[39:20];
  wire [15:0] height = state[55:40];
  wire [15:0] pitch = state[87:72];
  wire [15:0] roll = state[103:88];

  // ---- gamepad ------------------------------------------------------------------------

  reg [2:0] latch, clock;
  reg [1:0] data;
  reg [8:0] report;             // start, up, down, left, right, and four that are not used
  reg       complete;
  reg       start, up, down, left, right;

  wire tick = clock[2:1] == 2'b01;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      latch <= 3'b111;                  // so a pin that rests high is not an edge
      clock <= 3'b111;
      data <= 2'b00;
      report <= 9'd0;
      complete <= 1'b0;
      {start, up, down, left, right} <= 5'd0;
    end else begin
      latch <= {latch[1:0], pad_latch};
      clock <= {clock[1:0], pad_clock};
      data <= {data[0], pad_data};
      if (tick && !load) report <= {report[7:0], data[1]};
      if (tick && !load) complete <= 1'b0;
      else if (latch[2:1] == 2'b01) complete <= 1'b1;
      // Without a gamepad every bit is 1. Up and down together then mean no button.
      if (start_frame && complete)
        {start, up, down, left, right} <= report[7] && report[6] ? 5'd0 : report[8:4];
    end

  // ---- the change of each word ----------------------------------------------------------

  localparam EAST = 3'd0, NORTH = 3'd1, HEIGHT = 3'd2, PITCH = 3'd4, ROLL = 3'd5;

  wire first = n == 5'd5;               // one clock before bit 0
  wire tilting = pass == PITCH || pass == ROLL;
  wire more = pass == PITCH ? down : right && !left;
  wire less = pass == PITCH ? up : left && !right;
  wire [4:0] rate = pass == PITCH ? 5'd12 : 5'd13;      // bit 6 or 7: 64 or 128 a picture

  // After landing the nose and the wings lose an eighth of their angle every picture. That
  // bit is three places ahead in the chain. The angles are small then, so the highest five
  // bits are all the sign.
  wire eighth = n < 5'd19 ? state[3] : state[0];

  // Decided before the word starts to move: no climb on the ground or out of the top, and
  // no change of speed in the air or when it has stopped.
  reg still;
  wire stay = pass == HEIGHT ? landed || &state[15:8] && !state[47] :
      pass > ROLL && !(landed && state[7:0] != 8'd0);

  wire change = tilting ? (landed ? first || !eighth : less ? n >= rate : more && n == rate) :
      pass > ROLL ? !first : movement;
  wire moves = !crashed && !(first ? stay : still) && change;

  // Bit 0 of the change is not added at `first`: it is kept as the carry, which rounds.
  reg carry;
  wire turns = flying && n >= 5'd6 && n < (pass <= NORTH ? 5'd26 : pass <= ROLL ? 5'd22 : 5'd14);
  wire sum = state[0] ^ moves ^ carry;

  // Pressing start puts these numbers in: east 2048, north -65536, height 8192, speed 160.
  wire fresh = pass == EAST ? n == 5'd17 : pass == NORTH ? n >= 5'd22 : pass == HEIGHT ? n == 5'd19 :
      pass > ROLL && (n == 5'd11 || n == 5'd13);

  // ---- landing ----------------------------------------------------------------------------

  wire low = height[15:9] == 7'd0 && !(height[8] && height[7]);          // below 384
  wire over_runway = east[19:12] == 8'd0 && north[19:17] == 3'd0;
  wire level = (&pitch[15:10] || !(|pitch[15:10])) && (&roll[15:11] || !(|roll[15:11]));
  wire _unused = &{east[11:0], north[16:0], height[6:0], pitch[9:0], roll[10:0], 1'b0};
  wire flown = flying && pass > ROLL && n == 5'd26;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      state <= {8'd160, 48'd0, 16'd8192, -20'sd65536, 20'd2048};
      {crashed, landed} <= 2'b00;
      still <= 1'b0;
      carry <= 1'b0;
    end else begin
      if (first) still <= stay;
      carry <= first ? moves : state[0] & moves | carry & (state[0] | moves);
      if (tick && load) {crashed, landed, state} <= {data[1], crashed, landed, state[111:1]};
      else if (turns) state <= {start ? fresh : sum, state[111:1]};
      if (flown) begin
        if (start) {crashed, landed} <= 2'b00;
        else if (low && !landed && !crashed) {crashed, landed} <= over_runway && level ? 2'b01 : 2'b10;
      end
    end

endmodule
