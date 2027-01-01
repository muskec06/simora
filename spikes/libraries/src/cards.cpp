#include "lib.h"
#include <MFRC522.h>
#include <SdFat.h>
#include <XPT2046_Touchscreen.h>

SdFat sd;
MFRC522 reader(P1, P2);
XPT2046_Touchscreen touch(P3, P4);

void setup() {
  Serial.begin(115200);
  for (int p : {P0, P1, P3}) { pinMode(p, OUTPUT); digitalWrite(p, HIGH); }
  SPI.begin();
  if (begun("sdcard", sd.begin(SdSpiConfig(P0, SHARED_SPI, SD_SCK_MHZ(10))))) {
    FsFile f = sd.open("log.txt", O_RDWR | O_CREAT | O_TRUNC);
    for (int i = 1; i <= 3; i++) { f.print("line "); f.println(i); }
    f.close();
    char line[16] = "";
    f = sd.open("log.txt", O_RDONLY);
    f.fgets(line, sizeof line);
    f.fgets(line, sizeof line);
    line[6] = 0;
    head("sdcard"); value(f.fileSize(), 0); Serial.print(' '); Serial.println(line);
    f.close();
  }
  reader.PCD_Init();
  delay(50);
  if (begun("mfrc522", reader.PICC_IsNewCardPresent() && reader.PICC_ReadCardSerial())) {
    head("mfrc522"); Serial.print(' ');
    for (int i = 0; i < reader.uid.size; i++) { if (reader.uid.uidByte[i] < 16) Serial.print('0'); Serial.print(reader.uid.uidByte[i], HEX); }
    Serial.println();
    reader.PICC_HaltA();
  }
  if (begun("xpt2046", touch.begin())) {
    delay(10);
    if (begun("xpt2046", touch.touched())) {
      TS_Point p = touch.getPoint();
      head("xpt2046"); value(p.x, 0); value(p.y, 0); Serial.println();
    }
  }
  Serial.println("LIB end");
}
void loop() {}
