// Simora 6/04c firmware: a 240 x 320 screen's touch panel. Asks for three touches on known points, calibrates from
// them, then prints every touch in pixels and every lift. PENIRQ says when to look; the controller says where.
#include <verino.h>
#include <xpt2046.h>

namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3) || defined(CONFIG_IDF_TARGET_ESP32C6) || defined(CONFIG_IDF_TARGET_ESP32C5) || defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr vr::SpiBus kSpi{2, 6, 7, 2};   // SPI2: SCK GPIO6, MOSI GPIO7, MISO GPIO2
constexpr vr::PinId kCs = 10, kIrq = 3;
#elif defined(ESP_PLATFORM)
constexpr vr::SpiBus kSpi{3, 18, 23, 19};   // VSPI: SCK GPIO18, MOSI GPIO23, MISO GPIO19
constexpr vr::PinId kCs = 5, kIrq = 4;
#elif defined(VR_BACKEND_NUMICRO)
constexpr vr::SpiBus kSpi{0, 2, 0, 1};   // SPI0: SCK PA2, MOSI PA0, MISO PA1
constexpr vr::PinId kCs = 3, kIrq = 19;   // PA3, PB3
#elif defined(VR_BACKEND_SAMD21)
constexpr vr::SpiBus kSpi{4, 43, 42, 12};   // SERCOM4: SCK PB11, MOSI PB10, MISO PA12
constexpr vr::PinId kCs = 18, kIrq = 14;   // PA18, PA14
#elif defined(VR_BACKEND_MCUX)
constexpr vr::SpiBus kSpi{1, 2 * 32 + 12, 2 * 32 + 14, 2 * 32 + 15};   // LPSPI1: SCK GPIO3_IO12, MOSI GPIO3_IO14, MISO GPIO3_IO15
constexpr vr::PinId kCs = 4, kIrq = 3;   // GPIO1_IO04, GPIO1_IO03
#elif defined(VR_BACKEND_NRF52)
constexpr vr::SpiBus kSpi{3, 1 * 32 + 15, 1 * 32 + 13, 1 * 32 + 14};   // SPIM3: SCK P1.15, MOSI P1.13, MISO P1.14
constexpr vr::PinId kCs = 1 * 32 + 12, kIrq = 1 * 32 + 10;   // P1.12, P1.10
#else
constexpr vr::SpiBus kSpi{1, 0 * 16 + 5, 0 * 16 + 7, 0 * 16 + 6};   // SPI1: SCK PA5, MOSI PA7, MISO PA6
constexpr vr::PinId kCs = 0 * 16 + 4, kIrq = 1 * 16 + 1;            // PA4, PB1
#endif
vr::Spi spi{kSpi};
vr::Pin irq{kIrq, vr::InputPullup};
Xpt2046 touch{spi, kCs, &irq};

Xpt2046::Touch wait_touch() {
  for (;;) {
    if (touch.pressed())
      if (const auto t = touch.read()) return *t;
    vr::delay_ms(5);
  }
}
void wait_lift() {
  while (touch.pressed()) vr::delay_ms(5);
}
}  // namespace

VR_APP() {
  if (!vr::begin(touch)) vr::log::fatal("no touch controller");
  const Xpt2046::Point target[3] = {{24, 32}, {216, 160}, {120, 288}};
  Xpt2046::Raw raw[3];
  for (int i = 0; i < 3; ++i) {
    vr::log::info("TOUCH TARGET %d", i + 1);
    raw[i] = wait_touch().raw;
    vr::log::info("RAW %u %u", raw[i].x, raw[i].y);
    wait_lift();
  }
  const auto cal = Xpt2046::Calibration::from(raw, target);
  if (!cal) vr::log::fatal("these points do not calibrate");
  touch.calibrate(*cal);
  vr::log::info("CALIBRATED");
  for (;;) {
    const auto t = wait_touch();
    vr::log::info("AT %d %d, %u ohm", t.x, t.y, t.ohm);
    wait_lift();
    vr::log::info("LIFTED");
  }
}
