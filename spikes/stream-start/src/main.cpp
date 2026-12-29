// vr::AnalogStream at 10 Hz: nothing is available before the first conversion, and ten samples are there after ten periods.
#include <verino.h>
vr::AnalogStream s{23, 10};   // 10 Hz: 100 ms to the first sample
VR_APP() {
  vr::log::info("before: %u", unsigned(s.available()));
  vr::delay_ms(1050);
  vr::log::info("after: %u", unsigned(s.available()));
  for (;;) vr::delay_ms(1000);
}
