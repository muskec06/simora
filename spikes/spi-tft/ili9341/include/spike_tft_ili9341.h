// The spi-tft firmware on an ILI9341 240 x 320 panel (src/app.cpp is a link to ../../src/app.cpp): the same
// squares, and at n = 2 a third (blue) at (100, 260), below where a 240-row panel ends.
// Build: python -m simora build spikes/spi-tft/ili9341 -e esp32c3 --base --out spikes/spi-tft/.pio/build/esp32c3-ili9341
//        (and -e blackpill --out .../blackpill-ili9341)
#define SPIKE_TFT_ILI9341
