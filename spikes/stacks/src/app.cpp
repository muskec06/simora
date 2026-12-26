// Two stacks whose depths differ by a known number of equal frames: dig(DEPTH) and dig(kShallow) call themselves, a frame each time. The compiler says how
// large the frame is (-fstack-usage), checks/stack_depth.py compares. BARE: no tasks, main's own stack goes DEPTH frames deep.
// Twin (STACK small): the same calls in a stack that hardly holds them.
#include <verino.h>
#if !defined(BARE)
#include <verino_rtos.h>
#endif

#if !defined(DEPTH)
#define DEPTH 24
#endif
#if !defined(STACK)
#define STACK 6144
#endif

namespace {
constexpr int kShallow = 4;

[[gnu::noinline, gnu::noipa]] int dig(int n) {
  volatile uint8_t room[64];
  for (unsigned i = 0; i < sizeof room; ++i) room[i] = uint8_t(n + i);
  const int below = n > 1 ? dig(n - 1) : 0;
  return below + room[7];   // after the call: no tail call, so every frame stays
}

volatile int sink;
#if !defined(BARE)
void shallow() { for (;;) { sink = dig(kShallow); vr::delay_ms(100); } }
void deep() { for (;;) { sink = dig(DEPTH); vr::delay_ms(100); } }
vr::Task<6144> one{"shallow", 1, shallow};
vr::Task<STACK> two{"deep", 1, deep};
#endif
}  // namespace

VR_APP() {
  vr::log::info("STACKS start");
#if defined(BARE)
  for (;;) { sink = dig(DEPTH); vr::delay_ms(100); }
#else
  one.start();
  two.start();
  for (;;) vr::delay_ms(1000);
#endif
}
