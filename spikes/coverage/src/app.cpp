// Functions that run always, only with the button, never, or that nobody calls. The mark behind "runs:" is what checks/coverage_list.py and the unit
// tests compare the report with, function by function; so the expected list comes from here and not from a run.
// The app restarts itself once: what ran before the restart counts as well.
#include <verino.h>
#include <verino_watchdog.h>

#include "logic.h"

#define APART [[gnu::noinline, gnu::noipa, gnu::used]]   // a function of its own, whatever the optimiser thinks

namespace {
vr::Pin button{BUTTON, vr::InputPulldown};
volatile int sink;
volatile bool broken;   // nothing sets it

APART void first_start() { sink = 1; }                 // runs: always
APART void second_start() { sink = 2; }                // runs: always
APART void pressed() { sink = 3; }                     // runs: button
APART void on_fault() { sink = 4; }                    // runs: never
APART int scale(int v) { return v * 3; }               // runs: always   scale(int)
APART float scale(float v) { return v * 3.0f; }        // runs: button   scale(float)

struct Pump {
  APART void run() { on = true; }                      // runs: always   Pump::run
  APART void stop() { on = false; }                    // runs: button   Pump::stop
  volatile bool on = false;
};
Pump pump;

template <typename T>
APART T twice(T v) { return v + v; }                   // runs: always
}  // namespace

[[gnu::noinline]] int forgotten(int v) { return v * 7 + sink; }   // runs: nobody

VR_APP() {                                             // runs: always   vr_app_main
  vr::log::info("COVERAGE start");
  if (vr::reset_reason() != vr::Reset::Software) {
    first_start();
    vr::delay_ms(50);   // the line leaves the UART
    vr::restart();
  }
  second_start();
  vr::log::info("COVERAGE ready");
  pump.run();
  sink = scale(int(sink)) + twice(int(sink));
  sink = logic(0) + logic(5);
  for (;;) {
    if (button.read()) {
      pressed();
      pump.stop();
      sink = int(scale(float(sink)));
      sink = logic(300);
      vr::log::info("COVERAGE pressed");
      while (button.read()) vr::delay_ms(10);
    }
    if (broken) on_fault();
    vr::delay_ms(10);
  }
}
