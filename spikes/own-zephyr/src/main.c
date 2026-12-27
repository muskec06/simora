/* The app of spikes/own with Zephyr alone: a tick every 500 ms from a thread, and the board's button turns its LED over from a GPIO interrupt. */
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>

static const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static struct gpio_callback pressed;
static K_SEM_DEFINE(presses, 0, 10);

static void on_press(const struct device *port, struct gpio_callback *cb, uint32_t pins)
{
	k_sem_give(&presses);
}

static void watch(void)
{
	gpio_pin_configure_dt(&button, GPIO_INPUT);
	gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE);
	gpio_init_callback(&pressed, on_press, BIT(button.pin));
	gpio_add_callback(button.port, &pressed);
	gpio_pin_interrupt_configure_dt(&button, GPIO_INT_EDGE_TO_ACTIVE);
	for (int n = 1;; n++) {
		k_sem_take(&presses, K_FOREVER);
		gpio_pin_toggle_dt(&led);
		printk("PRESSED %d\n", n);
	}
}
K_THREAD_DEFINE(watcher, 1024, watch, NULL, NULL, NULL, 5, 0, 0);

int main(void)
{
	printk("START 1\n");
	for (int n = 1;; n++) {
		k_msleep(500);
		printk("TICK %d\n", n);
	}
}
