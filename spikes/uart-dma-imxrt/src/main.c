// Copyright (C) 2026 Mustafa Keceli. All rights reserved. See LICENSE.
// Simora phase 50/03: 96 bytes of 10 bits at 9600 baud, sent by the eDMA, are 100 ms (UART_TX_DONE comes two bytes earlier); then what comes in by DMA is told. No console: every line goes by DMA.
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <stdio.h>

static const struct device *const line = DEVICE_DT_GET(DT_NODELABEL(lpuart1));
static uint8_t __nocache in[2][64];
static char __nocache out[128];
static char heard[64];
static size_t count;
static int next;
K_SEM_DEFINE(sent, 0, 1);
K_SEM_DEFINE(came, 0, 1);

static void event(const struct device *dev, struct uart_event *e, void *user)
{
	switch (e->type) {
	case UART_TX_DONE:
		k_sem_give(&sent);
		break;
	case UART_RX_RDY:
		for (size_t i = 0; i < e->data.rx.len && count < sizeof heard - 1; i++) {
			heard[count++] = e->data.rx.buf[e->data.rx.offset + i];
		}
		k_sem_give(&came);
		break;
	case UART_RX_BUF_REQUEST:
		next ^= 1;
		uart_rx_buf_rsp(dev, in[next], sizeof in[next]);
		break;
	default:
		break;
	}
}

static uint32_t say(size_t n)   // microseconds until UART_TX_DONE
{
	uint32_t t0 = k_cycle_get_32();
	uart_tx(line, (uint8_t *)out, n, SYS_FOREVER_US);
	k_sem_take(&sent, K_FOREVER);
	return k_cyc_to_us_near32(k_cycle_get_32() - t0);
}

int main(void)
{
	uart_callback_set(line, event, NULL);
	for (int i = 0; i < 94; i++) {
		out[i] = '0' + i % 10;
	}
	out[94] = '\r';
	out[95] = '\n';
	uint32_t us = say(96);
	say(snprintf(out, sizeof out, "96 bytes: %u us\r\n", (unsigned)us));
	uart_rx_enable(line, in[0], sizeof in[0], 20000);
	for (;;) {
		k_sem_take(&came, K_FOREVER);
		k_sleep(K_MSEC(50));
		heard[count] = 0;
		say(snprintf(out, sizeof out, "heard %u: %s\r\n", (unsigned)count, heard));
		count = 0;
	}
}
