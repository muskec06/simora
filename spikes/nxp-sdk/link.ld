/* i.MX RT1064: code runs from the flash in the package (0x70000000), data in the DTCM. The boot ROM's header is at 0x1000, the vectors at 0x2000. */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x70000000, LENGTH = 4M
  DTCM (rw)  : ORIGIN = 0x20000000, LENGTH = 128K
}
ENTRY(Reset_Handler)
_estack = ORIGIN(DTCM) + LENGTH(DTCM);
SECTIONS
{
  .ivt 0x70001000 : { KEEP(*(.ivt)) } > FLASH
  .vectors 0x70002000 : { KEEP(*(.vectors)) } > FLASH
  .text : { *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
  .ARM.exidx : { *(.ARM.exidx*) } > FLASH
  .data : { _sdata = .; *(.data*) . = ALIGN(4); _edata = .; } > DTCM AT > FLASH
  _sidata = LOADADDR(.data);
  .bss (NOLOAD) : { _sbss = .; *(.bss*) *(COMMON) . = ALIGN(4); _ebss = .; end = .; } > DTCM
}
