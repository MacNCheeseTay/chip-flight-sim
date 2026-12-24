// Sends a pose and writes the next picture as a monitor would see it: the position on
// screen comes only from the sync pulses. The pose goes out straight after reset, or with
// +late while the first picture is being drawn, and then the second is written as well.
// With +still no pose is sent, and the inputs rest high.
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

  reg [103:0] pose;
  reg [8*200-1:0] name;
  integer i, file, x = 0, y = 0, clocks = 0, more = 0;
  reg hsync_was = 1, vsync_was = 1, drawing = 0;

  always @(negedge clk) begin
    // The horizontal pulse starts at pixel 656, the vertical one at line 490.
    x = hsync_was && !uo_out[7] ? 656 : x == 799 ? 0 : x + 1;
    if (x == 0) y = y + 1;
    if (vsync_was && !uo_out[3]) begin
      if (drawing && more == 0) begin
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

  initial #(3 * 420_000 * 40) $finish;    // three pictures: the sync pulses have failed

  initial begin
    if ($test$plusargs("still")) ui_in = 8'hff;
    if (!$value$plusargs("pose=%h", pose) || !$value$plusargs("out=%s", name)) $finish;
    file = $fopen(name, "wb");
    repeat (5) @(negedge clk);
    rst_n = 1;
    if ($test$plusargs("late")) begin
      more = 1;
      repeat (100 * 800) @(negedge clk);
    end
    // The spare inputs get noise, which must not matter.
    if (!$test$plusargs("still")) for (i = 103; i >= 0; i = i - 1) begin
      ui_in = {$random, 1'b0, pose[i]};
      repeat (3) @(negedge clk);
      ui_in[1] = 1;
      repeat (3) @(negedge clk);
    end
  end
endmodule
