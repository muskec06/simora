// The start of an i.MX RT1064 image without NXP's start-up files: the boot ROM's image vector table (reference manual IMXRT1064RM, "Image Vector Table and Boot Data"),
// the vectors, .data and .bss. Interrupt names are those of NXP's device header; the LPI2C driver brings its own handler (..._DriverIRQHandler).
#include <stdint.h>
#include "fsl_device_registers.h"

extern uint32_t _estack, _sidata, _sdata, _edata, _sbss, _ebss;
extern const uint32_t vectors[];
int main(void);

__attribute__((section(".ivt"), used)) static const uint32_t ivt[] = {0x402000D1, (uint32_t)vectors, 0, 0, 0, 0x70001000, 0, 0};

void Reset_Handler(void) {
    SystemInit();
    for (uint32_t *from = &_sidata, *to = &_sdata; to < &_edata;) *to++ = *from++;
    for (uint32_t *p = &_sbss; p < &_ebss;) *p++ = 0;
    main();
    for (;;) {}
}

void Default_Handler(void) { for (;;) {} }

#define HANDLER(name) void name(void) __attribute__((weak, alias("Default_Handler")))
HANDLER(SysTick_Handler);
HANDLER(LPUART1_IRQHandler);
HANDLER(PIT_IRQHandler);
HANDLER(GPIO5_Combined_0_15_IRQHandler);
HANDLER(LPI2C1_DriverIRQHandler);
HANDLER(LPSPI1_DriverIRQHandler);
HANDLER(CAN1_DriverIRQHandler);

#define ON(irq) [16 + irq]
__attribute__((section(".vectors"), used)) const uint32_t vectors[16 + NUMBER_OF_INT_VECTORS - 16] = {
    [0] = (uint32_t)&_estack, [1] = (uint32_t)Reset_Handler, [2] = (uint32_t)Default_Handler, [3] = (uint32_t)Default_Handler, [15] = (uint32_t)SysTick_Handler,
    ON(LPUART1_IRQn) = (uint32_t)LPUART1_IRQHandler, ON(LPI2C1_IRQn) = (uint32_t)LPI2C1_DriverIRQHandler, ON(PIT_IRQn) = (uint32_t)PIT_IRQHandler,
    ON(LPSPI1_IRQn) = (uint32_t)LPSPI1_DriverIRQHandler, ON(CAN1_IRQn) = (uint32_t)CAN1_DriverIRQHandler,
    ON(GPIO5_Combined_0_15_IRQn) = (uint32_t)GPIO5_Combined_0_15_IRQHandler,
};
