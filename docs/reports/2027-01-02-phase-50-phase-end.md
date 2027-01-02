# Simora progress report — 2027-01-02 — phase 50 phase end

## Summary
The report now tells when a DHT sensor answered with an old measurement, the last I2C unit without refused bytes has them, and the i.MX RT's UART works with DMA through Zephyr's own driver.
Main finding, made while the gate's run went on (51/01): Simora's I2C model of the i.MX RT and Verino's backend had the same wrong number for STOP and so agreed with each other. NXP's own driver showed it; both are mended.

## Finished steps (this period)
| Step | Commit | One sentence |
| --- | --- | --- |
| 50/01 | 7f6d2ef | An old answer of a DHT sensor is told with its age |
| 50/02 | 6d2faf2 | A refused byte on the USCI's I2C of the M031/M032 |
| 50/03 | 18fe132 | The eDMA of the i.MX RT for its UARTs; its PLL registers keep what is written |
| 50/04 | this commit | Gate: full run, version 0.17.0 |

## Measurements
| Metric | Value | Previous |
| --- | --- | --- |
| Unit tests | 1407 passed, 6 skipped | 1407 |
| Scenario pairs on Actions (run 53307955061) | 1462 right, 0 wrong | 1457 |
| Jobs of that run | 34 of 34 green | 33 of 34 |
| Parts tasks, pin checks, feature checks | 669, 1945 and 363 right, 0 wrong | the same |
| 96 bytes at 9600 baud by DMA until UART_TX_DONE | 97.92 ms (94 byte times: 97.92 ms) | not there |
| Models twin-checked / hardware-compared | 52 / 0 | 52 / 0 |

## New decisions
- None.

## Risks and open points
- A model and Verino's backend written by the same hand can share a mistake → 51/01b runs NXP's drivers against the board's other units and lists the same gap on the other families.
- Reset values of the i.MX RT's clock registers (CCM_CSCDR1 among them) are from memory or Renode's → docs/limits.md says so.
- The DMA requests of the i.MX RT's SPI and ADC are not connected → 51/02.

## Next
- Phase 51: NXP's SDK alone (01, nearly done), NXP's drivers per unit (01b), SPI with DMA (02), libopencm3 and plain CMSIS (03).
- Needed from the user: nothing; a CubeMX project of your own would open 46/04.
