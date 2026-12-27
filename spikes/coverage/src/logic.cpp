#include "logic.h"

namespace {
enum class Mode { Off, Slow, Fast, Broken };

[[gnu::noinline]] Mode choose(int input) {   // runs: always
  if (input < 0) {
    return Mode::Broken;
  }
  if (input == 0) return Mode::Off;
  if (input < 10) {
    return Mode::Slow;
  } else {
    return Mode::Fast;
  }
}

[[gnu::noinline]] int checksum(const unsigned char* data, int n) {   // runs: button
  int sum = 0;
  for (int i = 0; i < n; ++i) {
    sum = (sum << 1) ^ data[i];
    if (sum & 0x10000) {
      sum ^= 0x11021;
    }
  }
  return sum;
}

int limited(int v) {   // small enough for the compiler to put it into its caller, so it may be missing
  if (v > 1000) {
    v = 1000;
  }
  return v;
}

[[gnu::noinline]] int step(Mode m, int v) {   // runs: always
  switch (m) {
    case Mode::Off:
      return 0;
    case Mode::Slow:
      v += 3;
      break;
    case Mode::Fast:
      v = v * 5 + 1;
      break;
    case Mode::Broken:
      v = -1;
      break;
  }
  return limited(v);
}
}  // namespace

int logic(int input) {   // runs: always
  static const unsigned char frame[] = {0x42, 0x17, 0xFF, 0x80, 0x01};
  const Mode m = choose(input);
  int out = step(m, input);
  if (m == Mode::Fast) {
    out += checksum(frame, sizeof frame);
  }
  return out;
}
