// The little that Verilator's code for one clock needs of its library.
#pragma once
#include <stdint.h>

typedef uint8_t CData;
typedef uint16_t SData;
typedef uint32_t IData, EData;
typedef uint64_t QData;

template <int N> struct VlWide {
  EData m[N];
  EData &operator[](int i) { return m[i]; }
  const EData &operator[](int i) const { return m[i]; }
};
template <class T, int N> struct VlUnpacked {
  T m[N];
  T *data() { return m; }
  T &operator[](int i) { return m[i]; }
  constexpr const T &operator[](int i) const { return m[i]; }
};
namespace std {
typedef const char *string;
template <class T> struct reference { T &to; T &get() const { return to; } };
template <class T> reference<T> ref(T &to) { return {to}; }
}

#define VL_CACHE_LINE_BYTES 64
#define VL_IN8(name, high, low) CData name
#define VL_OUT8(name, high, low) CData name
#define VL_ATTR_COLD
#define VL_ATTR_UNUSED
#define VL_CONSTINIT_CXX20
#define VL_UNCOPYABLE(name)
#define VL_UNMOVABLE(name)
#define VL_DEBUG_IF(text)
#define VL_UNLIKELY(x) (x)
#define VL_UNPACKED_FILL(...)
#define VL_ZERO_W(bits, words) (words = {})
#define VL_REDXOR_32(x) __builtin_parity(x)
#define VL_EXTENDS_II(to, from, x) ((IData)((int32_t)((IData)(x) << (32 - (from))) >> (32 - (from))))
#define VL_GTES_III(bits, a, b) ((int32_t)VL_EXTENDS_II(32, bits, a) >= (int32_t)VL_EXTENDS_II(32, bits, b))
