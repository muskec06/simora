// Simora phase 42/01: a meter that counts every 10 ms in RAM and writes the count to flash only when the programmable voltage detector
// tells that VDD falls. At a start it says what started it and the count it found. PA1 high leaves the detector off (the twins).
// VDD is told from a fixed 1 V on PA0, which reads higher the lower VDDA is, and VREFINT (read_mv).
#include <verino.h>
#include <verino_settings.h>

namespace {
vr::Settings cfg{"meter"};
vr::Pin off{1, vr::InputPulldown};
vr::AnalogIn ref{0};
volatile uint32_t edges = 0;

bool by_power() {
#if defined(RCC_FLAG_PORRST)
  const bool yes = __HAL_RCC_GET_FLAG(RCC_FLAG_PORRST);
#elif defined(RCC_FLAG_PWRRST)
  const bool yes = __HAL_RCC_GET_FLAG(RCC_FLAG_PWRRST);
#else
  const bool yes = __HAL_RCC_GET_FLAG(RCC_FLAG_BORRST);
#endif
  __HAL_RCC_CLEAR_RESET_FLAGS();
  return yes;
}

#if defined(STM32C0)
void detector() {}                                    // the C071 has none
bool low() { return false; }
#else
void detector() {
#if !defined(STM32G0) && !defined(STM32H7)
  __HAL_RCC_PWR_CLK_ENABLE();
#endif
  PWR_PVDTypeDef d = {};
  d.PVDLevel = PWR_PVDLEVEL_6;
  d.Mode = PWR_PVD_MODE_IT_RISING_FALLING;
#if defined(STM32G0)
  HAL_PWREx_ConfigPVD(&d);
  HAL_PWREx_EnablePVD();
  HAL_NVIC_EnableIRQ(PVD_IRQn);
#else
  HAL_PWR_ConfigPVD(&d);
  HAL_PWR_EnablePVD();
#if defined(STM32L4) || defined(STM32G4)
  HAL_NVIC_EnableIRQ(PVD_PVM_IRQn);
#else
  HAL_NVIC_EnableIRQ(PVD_IRQn);
#endif
#endif
}
bool low() { return __HAL_PWR_GET_FLAG(PWR_FLAG_PVDO); }
#endif
}  // namespace

#if defined(STM32H7)
extern "C" void PVD_AVD_IRQHandler() {
#elif defined(STM32L4) || defined(STM32G4)
extern "C" void PVD_PVM_IRQHandler() {
#else
extern "C" void PVD_IRQHandler() {
#endif
#if defined(STM32G0)
  __HAL_PWR_PVD_EXTI_CLEAR_RISING_FLAG();
  __HAL_PWR_PVD_EXTI_CLEAR_FALLING_FLAG();
#elif !defined(STM32C0)
  __HAL_PWR_PVD_EXTI_CLEAR_FLAG();
#endif
  edges = edges + 1;
}

VR_APP() {
  uint32_t count = cfg.get<uint32_t>("count").value_or(0);
  vr::log::info("START by %s, count %u", by_power() ? "power" : "a reset", unsigned(count));
  if (!off.read()) detector();
  uint32_t seen = 0;
  vr::Every step{10}, tell{250};
  for (;;) {
    if (step) ++count;
    if (edges != seen) {
      seen = edges;
      if (low()) {
        cfg.set("count", count);
        vr::log::info("LOW, %u saved", unsigned(count));
      } else {
        vr::log::info("HIGH at edge %u", unsigned(seen));
      }
    }
    if (tell) {
      const auto raw = ref.read_raw();
      const auto mv = ref.read_mv();
      if (raw && mv && *raw) vr::log::info("VDD %u mV", unsigned(uint32_t(*mv) * 4095u / *raw));
      else vr::log::error("ADC");
    }
    vr::delay_ms(1);
  }
}
