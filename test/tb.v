// Plays the gamepad board and writes the next +pictures as a monitor would see them: the
// position on screen comes only from the sync pulses. +report is what the board says, and
// +state the 114 bits of the aircraft. They go out straight after reset, or with +late
// while the first picture is being drawn. Without either the inputs rest high.
`default_nettype none
`timescale 1ns / 1ps

module tb;
  reg clk = 0, rst_n = 0;
  reg [7:0] ui_in = 0;
  wire [7:0] uo_out, uio_out, uio_oe;
  tt_um_macncheesetay_banked_ground dut (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(ui_in), .uio_out(uio_out), .uio_oe(uio_oe),
      .ena(1'b1), .clk(clk), .rst_n(rst_n)
  );
  always #20 clk = ~clk;

  reg [113:0] state;
  reg [23:0] report;
  reg [8*200-1:0] name;
  integer i, file, x = 0, y = 0, clocks = 0, more;
  reg hsync_was = 1, vsync_was = 1, drawing = 0;

  always @(negedge clk) begin
    // The horizontal pulse starts at pixel 656, the vertical one at line 490.
    x = hsync_was && !uo_out[7] ? 656 : x == 799 ? 0 : x + 1;
    if (x == 0) y = y + 1;
    if (vsync_was && !uo_out[3]) begin
      if (drawing && more == 1) begin
        // One whole picture must be 800 x 525 clocks.
        $display("clocks per picture %0d", clocks);
        $fclose(file);
        $finish;
      end
      if (drawing) more = more - 1;
      drawing = 1;
      clocks = 0;
      y = 490 - 525;
    end
    clocks = clocks + 1;
    hsync_was = uo_out[7];
    vsync_was = uo_out[3];
    if (drawing && (uo_out[7] !== !(x >= 656 && x < 752) || uo_out[3] !== (y >= 492 - 525)
        || ^uo_out === 1'bx || {uio_out, uio_oe} !== 16'd0)) begin
      $display("wrong sync, unknown output or driven spare pin at %0d,%0d", x, y);
      $finish;
    end
    if (drawing && y >= 0 && y < 480 && x < 640) $fwrite(file, "%c",
        {2'b01, uo_out[0], uo_out[4], uo_out[1], uo_out[5], uo_out[2], uo_out[6]});
    else if (drawing && {uo_out[0], uo_out[4], uo_out[1], uo_out[5], uo_out[2], uo_out[6]} !== 6'd0) begin
      $display("not black outside the picture at %0d,%0d", x, y);
      $finish;
    end
  end

  // The sync pulses have failed if this takes two pictures more than asked for.
  initial begin
    #1 repeat (more + 2) #(420_000 * 40);
    $finish;
  end

  task send(input value);
    begin
      // The spare inputs get noise, which must not matter.
      {ui_in[7], ui_in[3:0]} = $random;
      ui_in[6:5] = {value, 1'b0};
      repeat (3) @(negedge clk);
      ui_in[5] = 1;
      repeat (3) @(negedge clk);
    end
  endtask

  initial begin
    if (!$value$plusargs("out=%s", name) || !$value$plusargs("pictures=%d", more)) $finish;
    file = $fopen(name, "wb");
    if (!$test$plusargs("report") && !$test$plusargs("state")) ui_in = 8'hff;
    repeat (5) @(negedge clk);
    rst_n = 1;
    if ($test$plusargs("late")) repeat (100 * 800) @(negedge clk);
    if ($value$plusargs("report=%h", report)) begin
      // Two gamepads if there is time for it. The second one goes first.
      for (i = $test$plusargs("late") ? 23 : 11; i >= 0; i = i - 1) send(report[i]);
      ui_in[4] = 1;
      repeat (3) @(negedge clk);
      ui_in[4] = 0;
    end
    if ($value$plusargs("state=%h", state)) begin
      ui_in[4] = 1;
      for (i = 0; i < 114; i = i + 1) send(state[i]);
      ui_in[4] = 0;
    end
  end
endmodule
