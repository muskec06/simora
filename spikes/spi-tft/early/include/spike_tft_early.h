// The spi-tft firmware with commands sent too early after a software reset (timing twin; src/app.cpp is a link
// to ../../src/app.cpp). Build: python -m simora build spikes/spi-tft/early -e esp32c3 --base
//   --out spikes/spi-tft/.pio/build/esp32c3-early
#define SPIKE_TFT_EARLY
