// Moves the aircraft without drawing. Reads lines of "state lean report", puts the state
// and D's step to the right into the chip, and writes the state after the move. The rest of
// the work for the picture is cut short.
`default_nettype none
`timescale 1ns / 1ps

module steps;
  reg clk = 0, rst_n = 0;
  reg [7:0] ui_in = 0;
  tt_um_macncheesetay_banked_ground dut (
      .ui_in(ui_in), .uo_out(), .uio_in(8'd0), .uio_out(), .uio_oe(),
      .ena(1'b1), .clk(clk), .rst_n(rst_n)
  );
  always #20 clk = ~clk;

  reg [8*200-1:0] in, out;
  reg [113:0] state;
  reg [12:0] lean;
  reg [11:0] report;
  integer lines, file, i;

  // The highest bits of a report, taking 6 clocks each.
  task send(input [11:0] bits, input integer count);
    for (i = 11; i > 11 - count; i = i - 1) begin
      ui_in[6:5] = {bits[i], 1'b0};
      repeat (3) @(negedge clk);
      ui_in[5] = 1;
      repeat (3) @(negedge clk);
    end
  endtask

  task latch;
    begin
      ui_in[4] = 1;
      repeat (3) @(negedge clk);
      ui_in[4] = 0;
    end
  endtask

  // The gap between pictures begins, which starts a move.
  task start;
    begin
      wait (!dut.frame.busy);
      dut.x = 799;
      dut.y = 479;
      wait (dut.frame.busy);
      @(negedge clk);
    end
  endtask

  task stop;
    begin
      dut.frame.busy = 0;
      dut.frame.n = 0;
      dut.frame.pass = 0;
    end
  endtask

  // A move that never starts or ends must fail, not hang.
  initial #30_000_000 $finish;

  initial begin
    if (!$value$plusargs("in=%s", in) || !$value$plusargs("out=%s", out)) $finish;
    lines = $fopen(in, "r");
    file = $fopen(out, "w");
    repeat (5) @(negedge clk);
    rst_n = 1;
    while ($fscanf(lines, "%h %h %h", state, lean, report) == 3) begin
      send(report, 12);
      latch;
      // The chip has the buttons now. Neither half a report before the move nor a whole one
      // during it may change them.
      send(~report, 5);
      {dut.flight.crashed, dut.flight.landed, dut.flight.state} = state;
      dut.frame.d_dx = lean;
      start;
      wait (dut.flying);
      send(~report, 12);
      latch;
      wait (!dut.flying);
      @(negedge clk);
      stop;
      $fdisplay(file, "%h", {dut.flight.crashed, dut.flight.landed, dut.flight.state});
    end
    $finish;
  end
endmodule
