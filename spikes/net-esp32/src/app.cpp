// Network spike: Ethernet (openeth) up, DHCP from QEMU's user-mode NAT, then an HTTP GET to a server on the
// host (10.0.2.2 from inside the NAT). Logs "NET ip ...", "NET http <status line>", "NET body <first line>".
#include <verino.h>

#include <cstring>

#include "esp_eth.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "lwip/sockets.h"
#ifdef NET_SNTP
#include <ctime>

#include "esp_netif_sntp.h"
#endif

#ifndef NET_HOST_PORT
#define NET_HOST_PORT 8099
#endif

namespace {
volatile bool g_ip = false;

void on_ip(void*, esp_event_base_t, int32_t, void* data) {
  auto* e = static_cast<ip_event_got_ip_t*>(data);
  vr::log::info("NET ip " IPSTR, IP2STR(&e->ip_info.ip));
  g_ip = true;
}

bool eth_up() {
  esp_netif_init();
  esp_event_loop_create_default();
  esp_netif_config_t cfg = ESP_NETIF_DEFAULT_ETH();
  esp_netif_t* netif = esp_netif_new(&cfg);
  eth_mac_config_t mac_cfg = ETH_MAC_DEFAULT_CONFIG();
  eth_phy_config_t phy_cfg = ETH_PHY_DEFAULT_CONFIG();
  phy_cfg.autonego_timeout_ms = 100;
  esp_eth_mac_t* mac = esp_eth_mac_new_openeth(&mac_cfg);
  esp_eth_phy_t* phy = esp_eth_phy_new_generic(&phy_cfg);
  esp_eth_config_t eth_cfg = ETH_DEFAULT_CONFIG(mac, phy);
  esp_eth_handle_t h = nullptr;
  if (esp_eth_driver_install(&eth_cfg, &h) != ESP_OK) return false;
  esp_netif_attach(netif, esp_eth_new_netif_glue(h));
  esp_event_handler_register(IP_EVENT, IP_EVENT_ETH_GOT_IP, on_ip, nullptr);
  return esp_eth_start(h) == ESP_OK;
}

void http_get() {
  int s = socket(AF_INET, SOCK_STREAM, 0);
  sockaddr_in a{};
  a.sin_family = AF_INET;
  a.sin_port = htons(NET_HOST_PORT);
  a.sin_addr.s_addr = inet_addr("10.0.2.2");
  if (connect(s, reinterpret_cast<sockaddr*>(&a), sizeof(a)) != 0) {
    vr::log::error("NET connect failed errno %d", errno);
    close(s);
    return;
  }
  const char* req = "GET /hello HTTP/1.0\r\nHost: host\r\n\r\n";
  send(s, req, strlen(req), 0);
  char buf[256] = {};
  int n = 0, k;
  while (n < int(sizeof(buf)) - 1 && (k = recv(s, buf + n, sizeof(buf) - 1 - n, 0)) > 0) n += k;
  close(s);
  char* eol = strstr(buf, "\r\n");
  if (eol) *eol = 0;
  vr::log::info("NET http %s", buf);
  char* body = eol ? strstr(eol + 2, "\r\n\r\n") : nullptr;
  if (body) vr::log::info("NET body %s", body + 4);
}

#ifdef NET_SERVER
// A server on the device (S1-11): the host reaches it through QEMU's hostfwd. GET /status -> "device ok n=<count>";
// POST /led with a body -> "led <body>"; anything else -> 404.
void serve() {
  int srv = socket(AF_INET, SOCK_STREAM, 0);
  sockaddr_in a{};
  a.sin_family = AF_INET;
  a.sin_port = htons(80);
  a.sin_addr.s_addr = htonl(INADDR_ANY);
  if (bind(srv, reinterpret_cast<sockaddr*>(&a), sizeof(a)) != 0 || listen(srv, 2) != 0) {
    vr::log::error("NET bind failed errno %d", errno);
    return;
  }
  vr::log::info("NET listening on 80");
  int count = 0;
  for (;;) {
    int c = accept(srv, nullptr, nullptr);
    if (c < 0) continue;
    char req[256] = {};
    int n = recv(c, req, sizeof(req) - 1, 0);
#ifdef NET_FORGET   // twin of scenario-server-heap: a copy of each request that nobody frees
    if (char* copy = static_cast<char*>(malloc(NET_FORGET))) copy[0] = req[0];
#endif
    char out[160];
    const char* status = "200 OK";
    char text[96];
    if (n > 0 && !strncmp(req, "GET /status ", 12)) {
      snprintf(text, sizeof(text), "device ok n=%d", ++count);
    } else if (n > 0 && !strncmp(req, "POST /led ", 10)) {
      const char* b = strstr(req, "\r\n\r\n");
      snprintf(text, sizeof(text), "led %s", b ? b + 4 : "");
    } else {
      status = "404 Not Found";
      snprintf(text, sizeof(text), "no such page");
    }
    int len = snprintf(out, sizeof(out), "HTTP/1.0 %s\r\nContent-Length: %d\r\n\r\n%s", status,
                       int(strlen(text)), text);
    send(c, out, len, 0);
    vr::log::info("NET served %s", status);
    close(c);
  }
}
#endif
#ifdef NET_SNTP
// S2-02: SNTP by name (DNS and SNTP both answered by the runner over UDP), then the clock after 2 s.
void log_time(const char* what) {
  time_t t = time(nullptr);
  tm u{};
  gmtime_r(&t, &u);
  char text[32];
  strftime(text, sizeof(text), "%Y-%m-%d %H:%M:%S", &u);
  vr::log::info("NET %s %s", what, text);
}

void sntp() {
  esp_sntp_config_t cfg = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
  esp_netif_sntp_init(&cfg);
  if (esp_netif_sntp_sync_wait(pdMS_TO_TICKS(5000)) != ESP_OK) vr::log::fatal("NET sntp timeout");
  log_time("time");
  vr::delay_ms(2000);
  log_time("later");
}
#endif
}  // namespace

VR_APP() {
  if (!eth_up()) vr::log::fatal("NET ethernet failed");
  for (int i = 0; i < 500 && !g_ip; ++i) vr::delay_ms(10);
  if (!g_ip) vr::log::fatal("NET no ip");
#if defined(NET_SERVER)
  serve();
#elif defined(NET_SNTP)
  sntp();
#else
  http_get();
#endif
  for (;;) vr::delay_ms(1000);
}
