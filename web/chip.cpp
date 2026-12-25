// The finished layout of the chip, running in a web page. Every clock of every picture that is
// drawn goes through the gates of the netlist that Tiny Tapeout's build made (gates.inc, see
// build.py).
//
// One chip after another that takes far too long, so a picture is cut into 105 pieces of 5
// lines, and 105 copies of the chip do one piece each, all at once: a gate is an instruction
// or two on 128 bits, one bit for each copy. For that, every copy needs the state in
// which the one before it will stop. Those states are only guesses: the source of the chip,
// compiled by Verilator, runs through the work between two pictures, and `skip` jumps over
// the lines, where little changes. Every copy starts a bit early, so each guess is checked:
// where two pieces join, all the registers of both copies have to agree.

#include <wasm_simd128.h>

#include "verilated.h"
class Chip__Syms;
#include "Chip___024root.h"
struct Chip__Syms {};
#include "source.inc"

typedef Chip___024root Root;
typedef v128_t V;               // one bit for each copy
#include "gates.inc"

#define EXPORT(name) extern "C" __attribute__((export_name(#name)))
#define R(name) (now->tt_um_macncheesetay_banked_ground__DOT__##name)

enum {
  WIDTH = 640, HEIGHT = 480, LINE = 800,
  PIECE = 5 * LINE,
  EARLY = 146,                  // a piece starts at pixel 654 of the line before, where the chip rests
  FIRST = 7,                    // copies 7 to 15 do the 45 lines between pictures
  SHOWN = 16,                   // copies 16 to 111 do the 480 lines of the picture
  END = SHOWN + HEIGHT / 5,
};

// ---- the source ---------------------------------------------------------------------------

struct alignas(Root) Registers { uint8_t bytes[sizeof(Root)]; };
static Registers registers;     // always at pixel 654 of a line, from line 479 on
static Root *const now = (Root *)&registers;
static uint8_t pins[PIECE];     // ui_in during the first piece

static void run(int clocks, const uint8_t *ui_in) {
  Registers copy = registers;   // the compiler can keep a local one out of memory
  Root *c = (Root *)&copy;
  for (int i = 0; i < clocks; i++) {
    c->__VprimaryPorts.ui_in = ui_in ? ui_in[i] : 0;
    Chip___024root___nba_sequent__TOP__0(c);
  }
  registers = copy;
}

static uint32_t turn(uint32_t word, int clocks) {       // 27 bits, one place down each clock
  int n = clocks % 27;
  return (word >> n | word << (27 - n)) & 0x7ffffff;
}

// Jumps over whole lines in which only the line values are stepped, or nothing happens.
static void skip(int lines, int steps, int y) {
  uint32_t n_dy = VL_EXTENDS_II(32, 17, R(frame__DOT__n_dy)), n_line = R(frame__DOT__n_line);
  R(y) = y;
  R(frame__DOT__t) = turn(R(frame__DOT__t), lines * LINE);
  R(frame__DOT__a) = turn(R(frame__DOT__a), lines * LINE);
  if (!steps) return;
  R(frame__DOT__d_line) = R(frame__DOT__d_line) + steps * VL_EXTENDS_II(32, 13, R(frame__DOT__d_dy)) & 0x3fffff;
  R(frame__DOT__e_line) = R(frame__DOT__e_line) + steps * VL_EXTENDS_II(32, 17, R(frame__DOT__e_dy)) & 0x3ffffff;
  R(frame__DOT__n_line) = n_line + steps * n_dy & 0x3ffffff;
  // The adder's word still holds the last sum, and one bit more: that one adds the lowest bit
  // of the new value, which has come round by then.
  uint32_t sum = (n_line + (steps - 1) * n_dy & 0x3ffffff) + (n_dy & 0x3ffffff);
  R(frame__DOT__a) = turn(sum ^ (sum & 1 ^ n_dy >> 31) << 26, 572);
  // While a line is stepped, bits of t pass by registers of the square root and of flight.v,
  // which has the word `height` selected then.
  uint32_t t = R(frame__DOT__t), east = R(flight__DOT__state)[0], height = R(flight__DOT__state)[1] >> 8;
  R(frame__DOT__pair_low) = t >> 15 & 1;
  R(frame__DOT__pair_high) = t >> 16 & 1;
  R(flight__DOT__still) = R(flight__DOT__landed) || (east >> 8 & 255) == 255 && !(height >> 7 & 1);
  R(flight__DOT__carry) = east & 1 && t & 0x3fffff && !R(flight__DOT__still) && !R(flight__DOT__crashed);
}

// ---- the gates ----------------------------------------------------------------------------

static V met[FLOPS];            // where each piece really begins
static V last[FLOPS];           // where the picture before ended
static bool follows;            // that picture was drawn too
static uint8_t ones[FLOPS];     // in how many of the pieces each register begins as a 1
static uint8_t shown[5][WIDTH][HEIGHT / 5];
static uint32_t pixels[HEIGHT][WIDTH];

static void show(uint8_t *column) {
  const V bit = wasm_i8x16_const(1, 2, 4, 8, 16, 32, 64, -128, 1, 2, 4, 8, 16, 32, 64, -128);
  for (int k = 0; k < HEIGHT / 5 / 16; k++) {
    const V from = wasm_i8x16_add(wasm_i8x16_splat(SHOWN / 8 + 2 * k), wasm_i8x16_const(0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1));
    V colours = wasm_i32x4_const_splat(0);
    for (int pin = 0; pin < 8; pin++) {
      V on = wasm_i8x16_eq(wasm_i8x16_swizzle(s[uo_out[pin]], from) & bit, bit);
      colours |= on & wasm_i8x16_splat(1 << pin);
    }
    wasm_v128_store(column + 16 * k, colours);
  }
}

// uo_out drives a Tiny VGA board: red, green and blue, high bits on pins 0 to 2, low on 4 to 6.
static uint32_t colour(int uo) {
  uint32_t rgba = 0xff000000;
  for (int i = 0; i < 3; i++) rgba |= (uo >> i & 1) * 170 + (uo >> (4 + i) & 1) * 85 << 8 * i;
  return rgba;
}

// Runs all pieces and returns how many registers differ at a join.
static int draw() {
  for (int t = 0; t < EARLY + PIECE; t++) {
    if (t == EARLY)
      for (int i = 0; i < FLOPS; i++) met[i] = s[i];
    // Only the first piece has anything on its pins.
    uint32_t ui_in = t < PIECE ? pins[t] : 0;
    V ui[3];
    for (int i = 0; i < 3; i++) ui[i] = wasm_i32x4_make((ui_in >> (4 + i) & 1) << FIRST, 0, 0, 0);
    gates(ui[0], ui[1], ui[2]);
    int x = (t - EARLY) % LINE;
    if (t >= EARLY && x < WIDTH) show(shown[(t - EARLY) / LINE][x]);
  }

  uint32_t palette[256];
  for (int i = 0; i < 256; i++) palette[i] = colour(i);
  for (int y = 0; y < HEIGHT; y++)
    for (int x = 0; x < WIDTH; x++) pixels[y][x] = palette[shown[y % 5][x][y / 5]];

  int wrong = 0;
  for (int i = 0; i < FLOPS; i++) {
    const uint8_t *begins = (uint8_t *)&met[i], *ends = (uint8_t *)&s[i], *before = (uint8_t *)&last[i];
    auto at = [](const uint8_t *bits, int copy) { return bits[copy >> 3] >> (copy & 7) & 1; };
    bool differ = follows && at(begins, FIRST) != at(before, END - 1);
    for (int copy = FIRST + 1; copy < END; copy++) differ |= at(begins, copy) != at(ends, copy - 1);
    wrong += differ;
    ones[i] = 0;
    for (int copy = FIRST; copy < END; copy++) ones[i] += at(begins, copy);
    last[i] = s[i];
  }
  return wrong;
}

// ---- the page -----------------------------------------------------------------------------

EXPORT(reset) void reset() {
  now->__VprimaryPorts.rst_n = 0;
  Chip___024root___stl_comb__TOP__0(now);
  Chip___024root___nba_sequent__TOP__0(now);
  now->__VprimaryPorts.rst_n = 1;
  run(LINE - EARLY, nullptr);
  follows = false;
}

// The next picture. `buttons` has right in bit 0, then left, down, up and start. Without
// `drawn` the aircraft only moves, for a computer that can't draw them all.
EXPORT(picture) int picture(int buttons, bool drawn) {
  // The gamepad board: 12 bits, then the latch, all before the aircraft moves on line 483.
  uint32_t report = buttons << 4;
  for (int t = 0; t < PIECE; t++) pins[t] = 0;
  for (int t = 0; t < 12 * 160; t++) pins[200 + t] = (report >> (11 - t / 160) & 1) << 6 | (t % 160 >= 80) << 5;
  for (int t = 0; t < 252; t++) pins[2200 + t] = 1 << 4;

  for (int i = 0; i < FLOPS; i++) s[i] = wasm_i32x4_const_splat(0);
  int copy = FIRST;
  for (int line = 479; line < 509; line += 5) {         // the work ends on line 509
    if (drawn) load(copy++, now);
    run(PIECE, line == 479 ? pins : nullptr);
  }
  if (drawn) load(copy++, now);
  for (int line = 514; line <= 524; line += 5) {
    skip(5, 0, line);
    if (drawn) load(copy++, now);
  }
  for (int line = 4; line < HEIGHT; line += 5) {
    skip(5, 5, line);
    if (drawn && line < 479) load(copy++, now);
  }
  Chip___024root___stl_comb__TOP__0(now);
  int wrong = drawn ? draw() : 0;
  follows = drawn;
  return wrong;
}

EXPORT(screen) uint32_t *screen() { return &pixels[0][0]; }
EXPORT(registers_on) uint8_t *registers_on() { return ones; }
EXPORT(landed) int landed() { return R(flight__DOT__landed); }
EXPORT(crashed) int crashed() { return R(flight__DOT__crashed); }
EXPORT(gate_count) int gate_count() { return GATES; }
EXPORT(flop_count) int flop_count() { return FLOPS; }
