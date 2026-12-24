// Two tasks (FreeRTOS): the lamp task blinks at a steady pace while the app works for half a second on each press of the button.
// The press goes from the interrupt to the app through a queue. Pins come from include/pins.h, which the workbench writes from the parts you add.
#include <verino.h>
#include <verino_rtos.h>
#include "pins.h"

vr::Pin lamp{pins::LAMP, vr::Output};
vr::Pin button{pins::BUTTON, vr::InputPullup};   // pressed = low
vr::Queue<uint32_t, 8> presses;                  // when each press came, in ms
volatile uint32_t toggles = 0;

// Priority 5 is above the app's 1: this task runs whenever its delay is over, whatever the app does.
vr::Task<2048> blinker{"blinker", 5, [] {
  for (;;) {
    lamp.toggle();
    toggles = toggles + 1;
    vr::delay_ms(100);
  }
}};

VR_APP() {
  button.on_falling([] { presses.send(vr::millis()); });
  blinker.start();
  vr::log::info("ready: press the button");
  uint32_t last = 0, jobs = 0;
  for (;;) {
    const auto at = presses.receive(vr::kForever);   // the app sleeps here
    if (!at || (jobs && *at - last < 50)) continue;  // contact bounce
    last = *at;
    const uint32_t before = toggles, start = vr::millis();
    while (vr::millis() - start < 500) {             // a job that never waits
    }
    vr::log::info("job %u done, the lamp toggled %u times meanwhile", unsigned(++jobs), unsigned(toggles - before));
  }
}
