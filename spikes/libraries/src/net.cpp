#include "lib.h"
#include <ArduinoHttpClient.h>
#include <ArduinoJson.h>
#include <ETH.h>   // of the core: it drives the W5500
#include <MQTT.h>
#include <NetworkClient.h>
#include <PubSubClient.h>

static const char *kHost = "10.0.2.100";
NetworkClient a, b, c;
PubSubClient one(a);
MQTTClient two;
HttpClient http(c, kHost, 80);
String gotOne = "-", gotTwo = "-";

static void heard(String &, String &p) { gotTwo = p; }

void setup() {
  Serial.begin(115200);
  SPI.begin();
  bool up = ETH.begin(ETH_PHY_W5500, 1, P0, -1, -1, SPI);
  for (uint32_t t = millis(); up && !ETH.hasIP() && millis() - t < 6000;) delay(10);
  one.setServer(kHost, 1883);
  one.setCallback([](char *, byte *p, unsigned n) { gotOne = ""; while (n--) gotOne += char(*p++); });
  if (begun("pubsubclient", up && one.connect("one"))) {
    one.subscribe("cmd/one");
    one.publish("tele/one", "hello");
    for (int i = 0; i < 20; i++) { one.loop(); delay(5); }
    Serial.println("one listens");
    for (uint32_t t = millis(); gotOne == "-" && millis() - t < 2000; delay(5)) one.loop();
    head("pubsubclient"); value(one.connected(), 0); Serial.println(" " + gotOne);
  }
  two.begin(kHost, b);
  two.onMessage(heard);
  if (begun("mqtt-256dpi", up && two.connect("two"))) {
    two.subscribe("cmd/two");
    two.publish("tele/two", "hello");
    Serial.println("two listens");
    for (uint32_t t = millis(); gotTwo == "-" && millis() - t < 2000; delay(5)) two.loop();
    head("mqtt-256dpi"); value(two.connected(), 0); Serial.println(" " + gotTwo);
  }
  if (begun("arduinohttpclient", up && http.get("/room") == 0)) {
    int status = http.responseStatusCode();
    String type;
    while (http.headerAvailable()) if (http.readHeaderName().equalsIgnoreCase("content-type")) type = http.readHeaderValue();
    String body = http.responseBody();
    head("arduinohttpclient"); value(status, 0); Serial.println(" " + type);
    JsonDocument d;
    if (begun("arduinojson", !deserializeJson(d, body))) { head("arduinojson"); value(d["t"].as<float>(), 2); value(d["on"][1].as<int>(), 0); Serial.println(); }
  }
  Serial.println("LIB end");
}
void loop() {}
