// Turns the pose into the numbers that describe one picture: how D, E and N start and
// step (see ground.py), and where the haze begins. Matches frame_setup in ground.py.
//
// There are about 36,000 clocks between pictures, so everything here goes one bit per
// clock, lowest bit first, through one-bit adders. A pass moves every 27-bit word once
// around; a word that is not being changed just goes round and comes back the same.
//
// The same machinery steps D, E and N down one line while the line above is drawn. Before
// a picture it also works out how far the aircraft moves, for flight.v.

`default_nettype none

module frame (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        start_frame,     // one clock: begin the work for a picture
    input  wire        start_line,      // one clock: move the line values down one line
    input  wire [12:0] east,
    input  wire [12:0] north,
    input  wire [15:0] height,
    input  wire [15:0] heading,
    input  wire [15:0] pitch,
    input  wire [15:0] roll,
    input  wire [ 7:0] speed,
    output wire        flying,          // flight.v now moves the word `pass`
    output reg  [ 5:0] pass,
    output reg  [ 4:0] n,               // bit number within the pass
    output wire        movement,        // by this much, with bit 0 at n = 6
    output reg  [12:0] d_dx,
    output reg  [16:0] e_dx,
    output reg  [16:0] n_dx,
    output reg  [18:0] haze,
    output reg  [21:0] d_line,
    output reg  [25:0] e_line,
    output reg  [25:0] n_line
);

  reg [12:0] d_dy;
  reg [16:0] e_dy, n_dy;

  // ---- the program ------------------------------------------------------------------

  localparam LOAD = 4'd0;     // 1 pass:   fill x, y, t and the angle z
  localparam TURN = 4'd1;     // 49 passes: rotate (x, y) by z
  localparam MUL = 4'd2;      // 13 passes: a = position * something
  localparam SAVE = 4'd3;     // 1 pass:   round and store a step
  localparam BEGIN = 4'd4;    // 5 passes: value at the top left pixel
  localparam TIMES325 = 4'd5; // 4 passes: a = 325 * height
  localparam ROOT = 4'd6;     // 21 passes: haze = 64 * sqrt(a)
  localparam LINE = 4'd7;     // 3 passes: step the line values, D then E then N
  localparam FLY = 4'd8;      // 7 passes: move the aircraft, one word in each

  localparam ZERO = 3'd0, ONE = 3'd1, HEIGHT = 3'd2, X = 3'd3, Y = 3'd4, T = 3'd5, SPEED = 3'd6;
  localparam PITCH = 2'd0, ROLL = 2'd1, HEADING = 2'd2;
  localparam AXIS_D = 2'd0, AXIS_E = 2'd1, AXIS_N = 2'd2;

  reg        busy;
  reg  [5:0] step;
  reg        up;              // second time round the loop: camera up instead of right

  reg  [3:0] op;
  reg  [2:0] x_from, y_from, t_from;
  reg        x_minus;
  reg  [1:0] angle_from, axis;

  always @* begin
    op = LOAD;
    x_from = X;
    y_from = ZERO;
    t_from = T;
    x_minus = 1'b0;
    angle_from = PITCH;
    axis = AXIS_D;
    case (step)
      // How far down the camera's right and up directions point.
      5'd0: x_from = ONE;
      5'd1: op = TURN;
      5'd2: angle_from = ROLL;
      5'd3: op = TURN;
      5'd4: op = SAVE;                                          // d_dx from y
      5'd5: op = SAVE;                                          // d_dy from x
      // The same directions along the ground, times height. Runs twice: right, then up.
      5'd6: x_from = HEIGHT;
      5'd7: op = TURN;
      5'd8: begin x_from = Y; angle_from = ROLL; end
      5'd9: op = TURN;
      5'd10: begin t_from = up ? X : Y; x_from = HEIGHT; angle_from = ROLL; end
      5'd11: op = TURN;
      5'd12: begin x_from = T; x_minus = up; y_from = up ? Y : X; angle_from = HEADING; end
      5'd13: op = TURN;                                         // x is north, y is east
      5'd14: begin op = MUL; axis = AXIS_E; end
      5'd15: begin op = SAVE; axis = AXIS_E; end
      5'd16: begin op = MUL; axis = AXIS_N; end
      5'd17: begin op = SAVE; axis = AXIS_N; end
      // Forward, which gives the values at the centre of the screen.
      5'd18: x_from = ONE;
      5'd19: op = TURN;
      5'd20: begin t_from = Y; x_from = HEIGHT; end
      5'd21: op = TURN;
      5'd22: angle_from = HEADING;
      5'd23: op = TURN;
      5'd24: op = BEGIN;
      5'd25: begin op = MUL; axis = AXIS_E; end
      5'd26: begin op = BEGIN; axis = AXIS_E; end
      5'd27: begin op = MUL; axis = AXIS_N; end
      5'd28: begin op = BEGIN; axis = AXIS_N; end
      5'd29: op = TIMES325;
      5'd30: op = ROOT;
      5'd31: begin op = LINE; axis = pass[1:0]; end
      // Comes first: the way the nose points, times the speed.
      6'd32: x_from = SPEED;
      6'd33: op = TURN;
      6'd34: begin t_from = Y; angle_from = HEADING; end
      6'd35: op = TURN;                                         // x north, y east, t up
      default: op = FLY;
    endcase
  end

  reg [5:0] last_pass;
  always @* case (op)
    TURN: last_pass = 6'd48;
    MUL: last_pass = 6'd12;
    BEGIN: last_pass = 6'd4;
    TIMES325: last_pass = 6'd3;
    ROOT: last_pass = 6'd20;
    LINE: last_pass = 6'd2;
    FLY: last_pass = 6'd6;
    default: last_pass = 6'd0;
  endcase

  wire last_bit = n == 5'd26;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      busy <= 1'b0;
      step <= 6'd0;
      up <= 1'b0;
      pass <= 6'd0;
      n <= 5'd0;
    end else if (!busy) begin
      busy <= start_frame | start_line;
      step <= start_line ? 6'd31 : 6'd32;
      up <= 1'b0;
    end else begin
      n <= last_bit ? 5'd0 : n + 5'd1;
      if (last_bit) begin
        pass <= pass == last_pass ? 6'd0 : pass + 6'd1;
        if (pass == last_pass) begin
          if (step == 6'd30 || step == 6'd31) busy <= 1'b0;
          up <= up | step == 6'd17;
          step <= step == 6'd17 && !up ? 6'd6 : op == FLY ? 6'd0 : step + 6'd1;
        end
      end
    end

  // ---- words that go round, lowest bit at [0] ---------------------------------------

  reg [26:0] x, y, z, a, t;
  reg x_sign, y_sign, minus_held;
  reg x_carry, y_carry, z_carry, a_carry, round_carry;

  wire first_bit = n == 5'd0;
  wire turning = op == TURN && pass[5:4] == 2'd0;
  wire scaling = op == TURN && pass[5:4] != 2'd0;     // undo the growth of x, then of y
  wire loading = op == LOAD;
  wire rooting = op == ROOT;

  // Words shifted down by pass[3:0] places, and a by one place.
  wire [5:0] ahead = {1'b0, n} + {2'b0, pass[3:0]};
  wire x_shifted = ahead > 6'd26 ? x_sign : x[pass[3:0]];
  wire y_shifted = ahead > 6'd26 ? y_sign : y[pass[3:0]];
  wire a_halved = last_bit ? a[0] : a[1];

  // Static numbers enter with their bit 0 at place `offset`.
  reg [3:0] offset;
  always @* case (op)
    LOAD: offset = 4'd8;
    MUL: offset = 4'd10;
    SAVE: offset = 4'd9;
    BEGIN: case (pass[2:0])
      3'd2: offset = 4'd6;
      3'd4: offset = 4'd4;
      default: offset = 4'd8;
    endcase
    TIMES325: case (pass[1:0])
      2'd0: offset = 4'd0;
      2'd1: offset = 4'd2;
      2'd2: offset = 4'd6;
      default: offset = 4'd8;
    endcase
    ROOT, FLY: offset = 4'd2;
    default: offset = 4'd0;
  endcase
  wire entered = n >= {1'b0, offset};
  wire [4:0] place = n - {1'b0, offset};
  wire height_bit = entered && !place[4] && height[place[3:0]];

  wire [2:0] speed_place = n[2:0] + 3'd3;                       // n - 5
  wire speed_bit = n >= 5'd5 && n < 5'd13 && speed[speed_place];

  // ---- the angle ----------------------------------------------------------------------

  // Angles beyond a quarter turn are turned half way round first, by negating x and y.
  wire [15:0] angle = angle_from == PITCH ? pitch : angle_from == ROLL ? roll : heading;
  wire half_turn = angle[15] ^ angle[14];
  wire angle_bit = entered && angle[place > 5'd14 ? 4'd14 : place[3:0]];

  reg [21:0] atan;
  always @* case (pass[3:0])
    4'd0: atan = {18'd131072, 4'd0};
    4'd1: atan = {18'd77376, 4'd0};
    4'd2: atan = {18'd40884, 4'd0};
    4'd3: atan = {18'd20753, 4'd0};
    4'd4: atan = {18'd10417, 4'd0};
    4'd5: atan = {18'd5213, 4'd0};
    4'd6: atan = {18'd2607, 4'd0};
    4'd7: atan = {18'd1304, 4'd0};
    4'd8: atan = {18'd652, 4'd0};
    4'd9: atan = {18'd326, 4'd0};
    4'd10: atan = {18'd163, 4'd0};
    4'd11: atan = {18'd81, 4'd0};
    4'd12: atan = {18'd41, 4'd0};
    4'd13: atan = {18'd20, 4'd0};
    4'd14: atan = {18'd10, 4'd0};
    default: atan = {18'd5, 4'd0};
  endcase
  wire atan_bit = n < 5'd22 && atan[n];

  // Sign of the angle left to turn, or of the square root's remainder.
  wire minus = first_bit ? (rooting ? x[26] : z[26]) : minus_held;

  wire z_other = turning & (atan_bit ^ ~minus);
  wire z_carry_in = first_bit ? turning & ~minus : z_carry;
  wire z_keep = loading ? angle_bit : z[0];
  wire z_new = z_keep ^ z_other ^ z_carry_in;

  // ---- square root --------------------------------------------------------------------

  // One result bit per pass, highest first. Two more bits of 325 * height join the
  // remainder each time, then 4 * result + 1 is taken away, or + 3 added back.
  reg pair_low, pair_high, x_late, x_later, haze_late;
  wire t_new;
  wire pair_here = {1'b0, n[4:1]} + pass[4:0] == 5'd12 && pass < 6'd13;
  wire haze_moves = rooting && entered && place < 5'd19;
  wire haze_new = pass != 6'd0 && (n == 5'd2 ? pass != 6'd1 && !minus : haze_late);
  wire remainder_bit = first_bit ? pair_low : n == 5'd1 ? pair_high : x_later;
  wire result_bit = first_bit || (n == 5'd1 ? minus : haze_moves && haze_new);

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      {pair_high, pair_low, x_late, x_later, haze_late} <= 5'd0;
      haze <= 19'd0;
    end else begin
      if (pair_here && n[0]) pair_high <= t_new;
      if (pair_here && !n[0]) pair_low <= t_new;
      if (pass >= 6'd13 && n == 5'd1) {pair_high, pair_low} <= 2'b00;
      x_late <= x[0];
      x_later <= x_late;
      haze_late <= haze[0];
      if (haze_moves) haze <= {haze_new, haze[18:1]};
    end

  // ---- x, y and t ---------------------------------------------------------------------

  function pick(input [2:0] from, input height_bit, input speed_bit, input one, input x0, input y0, input t0);
    case (from)
      ONE: pick = one;
      HEIGHT: pick = height_bit;
      X: pick = x0;
      Y: pick = y0;
      T: pick = t0;
      SPEED: pick = speed_bit;
      default: pick = 1'b0;
    endcase
  endfunction

  reg x_keep, x_other, x_minus_other, y_keep, y_other, y_minus_other;
  always @* begin
    x_keep = x[0];
    x_other = 1'b0;
    x_minus_other = 1'b0;
    y_keep = y[0];
    y_other = 1'b0;
    y_minus_other = 1'b0;
    if (loading) begin
      x_keep = 1'b0;
      x_other = pick(x_from, height_bit, speed_bit, n == 5'd20, x[0], y[0], t[0]);
      x_minus_other = half_turn ^ x_minus;
      y_keep = 1'b0;
      y_other = pick(y_from, height_bit, 1'b0, n == 5'd20, x[0], y[0], t[0]);
      y_minus_other = half_turn;
    end else if (turning) begin
      x_other = y_shifted;
      x_minus_other = !minus;
      y_other = x_shifted;
      y_minus_other = minus;
    end else if (scaling) begin
      if (pass == 6'd32) x_keep = a_halved;
      if (pass == 6'd48) y_keep = a_halved;
    end else if (rooting) begin
      x_keep = pass != 6'd0 && remainder_bit;
      x_other = pass != 6'd0 && result_bit;
      x_minus_other = pass != 6'd0 && !minus;
    end
  end
  wire x_in = x_other ^ x_minus_other;
  wire x_carry_in = first_bit ? x_minus_other : x_carry;
  wire y_in = y_other ^ y_minus_other;
  wire y_carry_in = first_bit ? y_minus_other : y_carry;

  assign t_new = rooting && pass == 6'd0 ? a[0] :
      loading ? pick(t_from, height_bit, 1'b0, 1'b0, x[0], y[0], t[0]) : t[0];

  // ---- stored steps ---------------------------------------------------------------------

  wire stepping = op == LINE;
  wire use_dy = stepping || (op == BEGIN ? pass[2:0] >= 3'd3 : op == SAVE && axis == AXIS_D ? step[0] : up);
  wire use_step = stepping || op == FLY && pass[2:0] == 3'd3 || op == BEGIN && pass != 6'd0 || op == SAVE || op == MUL && step < 5'd18;
  wire [1:0] step_axis = op == MUL ? AXIS_D : axis;
  wire move_d = busy && use_step && step_axis == AXIS_D && entered && place < 5'd13;
  wire move_e = busy && use_step && step_axis == AXIS_E && entered && place < 5'd17;
  wire move_n = busy && use_step && step_axis == AXIS_N && entered && place < 5'd17;

  wire d_step_bit = entered && (place < 5'd13 ? (use_dy ? d_dy[0] : d_dx[0]) : (use_dy ? d_dy[12] : d_dx[12]));
  wire e_step_bit = entered && (place < 5'd17 ? (use_dy ? e_dy[0] : e_dx[0]) : (use_dy ? e_dy[16] : e_dx[16]));
  wire n_step_bit = entered && (place < 5'd17 ? (use_dy ? n_dy[0] : n_dx[0]) : (use_dy ? n_dy[16] : n_dx[16]));
  wire step_bit = step_axis == AXIS_D ? d_step_bit : step_axis == AXIS_E ? e_step_bit : n_step_bit;

  // ---- movement of the aircraft ----------------------------------------------------------

  // East, north and up, then for the heading a sixteenth of how far the right wing is down.
  assign flying = busy && op == FLY;
  assign movement = pass[1:0] == 2'd0 ? y[0] : pass[1:0] == 2'd1 ? x[0] : pass[1:0] == 2'd2 ? t[0] : d_step_bit;

  // ---- a: products and sums ---------------------------------------------------------------

  localparam [15:0] SHRINK = 16'd39797;
  wire position_bit = axis == AXIS_E ? east[pass[3:0]] : north[pass[3:0]];
  wire ground_bit = axis == AXIS_E ? y[0] : axis == AXIS_N ? x[0] : step[0] ? x[0] : y[0];

  reg a_keep, a_other, a_minus_other;
  always @* begin
    a_keep = a[0];
    a_other = 1'b0;
    a_minus_other = 1'b0;
    case (op)
      TURN: begin
        a_keep = pass[3:0] != 4'd0 && a_halved;
        a_other = SHRINK[pass[3:0]] && (pass[5] ? y[0] : x[0]);
      end
      MUL: begin
        a_keep = pass != 6'd0 && a_halved;
        a_other = position_bit && (step < 5'd18 ? step_bit : !first_bit && t[26]);
        a_minus_other = up;
      end
      SAVE: begin
        a_keep = axis != AXIS_D && a_halved;
        a_other = ground_bit;
      end
      BEGIN: if (pass == 6'd0) begin
        a_keep = axis != AXIS_D && a_halved;
        a_other = axis == AXIS_D ? t[0] : ground_bit;
        a_minus_other = axis == AXIS_D;
      end else begin
        a_other = step_bit;
        a_minus_other = !pass[2];
      end
      TIMES325: begin
        a_keep = pass != 6'd0 && a[0];
        a_other = height_bit;
      end
      LINE: begin
        a_keep = axis == AXIS_D ? d_line[0] : axis == AXIS_E ? e_line[0] : n_line[0];
        a_other = step_bit;
      end
      default: ;
    endcase
  end
  wire a_in = a_other ^ a_minus_other;
  wire a_carry_in = first_bit ? a_minus_other : a_carry;
  wire a_new = a_keep ^ a_in ^ a_carry_in;

  // Rounding for SAVE: add half of the last place kept. The up direction is negated.
  wire round_minus = up;
  wire round_keep = a_new ^ round_minus;
  wire round_other = n == 5'd8;
  wire round_carry_in = first_bit ? round_minus : round_carry;
  wire rounded = round_keep ^ round_other ^ round_carry_in;

  // ---- line values ------------------------------------------------------------------------

  wire fill_line = op == BEGIN && pass[2];
  wire d_line_moves = busy && n < 5'd22 && (stepping || fill_line) && axis == AXIS_D;
  wire e_line_moves = busy && n < 5'd26 && (stepping || fill_line) && axis == AXIS_E;
  wire n_line_moves = busy && n < 5'd26 && (stepping || fill_line) && axis == AXIS_N;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      {x, y, z, a, t} <= 135'd0;
      {x_sign, y_sign, minus_held} <= 3'd0;
      {x_carry, y_carry, z_carry, a_carry, round_carry} <= 5'd0;
      {d_dx, e_dx, n_dx} <= 47'd0;
      {d_dy, e_dy, n_dy} <= 47'd0;
      {d_line, e_line, n_line} <= 74'd0;
    end else begin
      if (first_bit) begin
        x_sign <= x[26];
        y_sign <= y[26];
      end
      minus_held <= minus;

      x <= {x_keep ^ x_in ^ x_carry_in, x[26:1]};
      y <= {y_keep ^ y_in ^ y_carry_in, y[26:1]};
      z <= {z_new, z[26:1]};
      a <= {a_new, a[26:1]};
      t <= {t_new, t[26:1]};
      x_carry <= x_keep & x_in | x_carry_in & (x_keep | x_in);
      y_carry <= y_keep & y_in | y_carry_in & (y_keep | y_in);
      z_carry <= z_keep & z_other | z_carry_in & (z_keep | z_other);
      a_carry <= a_keep & a_in | a_carry_in & (a_keep | a_in);
      round_carry <= round_keep & round_other | round_carry_in & (round_keep | round_other);

      if (move_d && !use_dy) d_dx <= {op == SAVE ? rounded : d_dx[0], d_dx[12:1]};
      if (move_d && use_dy) d_dy <= {op == SAVE ? rounded : d_dy[0], d_dy[12:1]};
      if (move_e && !use_dy) e_dx <= {op == SAVE ? rounded : e_dx[0], e_dx[16:1]};
      if (move_e && use_dy) e_dy <= {op == SAVE ? rounded : e_dy[0], e_dy[16:1]};
      if (move_n && !use_dy) n_dx <= {op == SAVE ? rounded : n_dx[0], n_dx[16:1]};
      if (move_n && use_dy) n_dy <= {op == SAVE ? rounded : n_dy[0], n_dy[16:1]};

      if (d_line_moves) d_line <= {a_new, d_line[21:1]};
      if (e_line_moves) e_line <= {a_new, e_line[25:1]};
      if (n_line_moves) n_line <= {a_new, n_line[25:1]};
    end

endmodule
