// Ten requests a second, each with two buffers from the heap: BYTES that must come back and one whose size changes from request to request.
// FORGET (the twin): every FORGET-th request keeps its first buffer. LATE: one large buffer is taken for good in the middle of the run, which is no leak.
// DIG: request 20 goes that many frames of 1 KB deep; too many (the twin) and main's stack writes over the buffers of the heap, and nothing else tells.
#include <verino.h>

#include <cstdlib>
#include <cstring>

#if !defined(BYTES)
#define BYTES 96
#endif
#if !defined(FORGET)
#define FORGET 0
#endif
#if !defined(DIG)
#define DIG 0
#endif

namespace {
constexpr int kLate = 60;   // the request that takes the lasting buffer
constexpr int kDig = 20;    // the request that needs a deep stack

[[gnu::noinline, gnu::noipa]] int dig(int n) {   // DIG frames of main's stack, down towards the heap
  volatile uint8_t room[1024];
  for (unsigned i = 0; i < sizeof room; ++i) room[i] = uint8_t(n + i);
  const int below = n > 1 ? dig(n - 1) : 0;
  return below + room[7];
}

uint8_t* buffer(size_t n, int fill) {
  auto* p = static_cast<uint8_t*>(malloc(n));
  if (p) memset(p, fill, n);
  return p;
}
volatile int sink;
uint8_t* lasting;
}  // namespace

VR_APP() {
  vr::log::info("HEAP start");
  for (int n = 1;; ++n) {
    uint8_t* answer = buffer(BYTES, n);
    uint8_t* page = buffer(200 + 40 * (n % 7), n);
    if (!answer || !page) vr::log::error("no memory left at request %d", n);
    if (DIG && n == kDig) sink = dig(DIG);
    if (n == kLate) lasting = buffer(1000, n);
    vr::delay_ms(100);
    free(page);
    if (!FORGET || n % (FORGET ? FORGET : 1)) free(answer);
    if (n % 10 == 0) vr::log::info("REQUEST %d", n);
  }
}
