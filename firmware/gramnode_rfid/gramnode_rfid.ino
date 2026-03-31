/*
 * ╔══════════════════════════════════════════════════════════╗
 * ║  GramNode — RFID Reader Firmware v3.0                   ║
 * ║  ESP32 + MFRC522 RFID + Buzzer                          ║
 * ║  Manual Vitals Entry Mode                                ║
 * ╚══════════════════════════════════════════════════════════╝
 *
 * Function:
 *   Reads RFID tag UID and sends it to the kiosk via Serial.
 *   The kiosk then prompts the user to type in sensor values
 *   (heart rate, temperature, SpO2) manually.
 *
 * ┌──────────────────────────────────────────────────────────┐
 * │  ESP32 Pin Mapping                                       │
 * ├────────────┬─────────────────────────────────────────────┤
 * │  ESP32     │  Component                                  │
 * ├────────────┼─────────────────────────────────────────────┤
 * │  GPIO 5    │  RC522 SDA (SS)                             │
 * │  GPIO 22   │  RC522 RST                                  │
 * │  GPIO 18   │  RC522 SCK                                  │
 * │  GPIO 23   │  RC522 MOSI                                 │
 * │  GPIO 19   │  RC522 MISO                                 │
 * │  GPIO 13   │  Green LED (+) via 220Ω resistor            │
 * │  GPIO 14   │  Red LED (+) via 220Ω resistor              │
 * │  GPIO 4    │  Buzzer (+)                                 │
 * │  3.3V      │  RC522 3.3V  ⚠ NOT 5V!                     │
 * │  GND       │  RC522 GND, Buzzer (-), LEDs (-)            │
 * └────────────┴─────────────────────────────────────────────┘
 *
 * Serial Output Format (JSON — manual mode):
 *   {"uid":"A1B2C3D4","mode":"manual","device":"GramNode-01","scan_number":1}
 */

#include <SPI.h>
#include <MFRC522.h>

// ── Pin Definitions (ESP32 — VSPI Default) ───────────────
#define SS_PIN    5       // GPIO5  → RC522 SDA
#define RST_PIN   22      // GPIO22 → RC522 RST
#define SCK_PIN   18      // GPIO18 → RC522 SCK
#define MOSI_PIN  23      // GPIO23 → RC522 MOSI
#define MISO_PIN  19      // GPIO19 → RC522 MISO
#define GREEN_LED  13     // Green LED → GPIO13
#define RED_LED    14     // Red LED   → GPIO14
#define BUZZER_PIN 4      // Active buzzer → GPIO4
#define BAUD_RATE 115200

// ── Configuration ────────────────────────────────────────
#define READ_COOLDOWN_MS  3000
#define DEVICE_ID         "GramNode-01"

// ── Globals ──────────────────────────────────────────────
MFRC522 rfid(SS_PIN, RST_PIN);

String        lastUID         = "";
unsigned long lastReadTime    = 0;
unsigned long scanCount       = 0;

// ══════════════════════════════════════════════════════════
//  BUZZER FEEDBACK
// ══════════════════════════════════════════════════════════

void beep(int durationMs) {
  digitalWrite(BUZZER_PIN, HIGH);
  delay(durationMs);
  digitalWrite(BUZZER_PIN, LOW);
}

void beepSuccess() {
  // Short double-beep → scan accepted
  beep(80);
  delay(60);
  beep(80);
}

void beepReady() {
  // Rising tone → system ready
  beep(50);
  delay(80);
  beep(100);
  delay(80);
  beep(150);
}

void beepError() {
  // Long single beep → error
  beep(500);
}

// ══════════════════════════════════════════════════════════
//  SETUP
// ══════════════════════════════════════════════════════════
void setup() {
  Serial.begin(BAUD_RATE);

  // Pin modes
  pinMode(GREEN_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);
  digitalWrite(GREEN_LED, LOW);
  digitalWrite(RED_LED, LOW);

  // Initialize SPI with custom pins (ESP32 allows remapping)
  SPI.begin(SCK_PIN, MISO_PIN, MOSI_PIN, SS_PIN);
  rfid.PCD_Init();
  delay(100);

  // Verify RFID module connection
  byte version = rfid.PCD_ReadRegister(rfid.VersionReg);
  if (version == 0x00 || version == 0xFF) {
    Serial.println("{\"error\":\"RFID_NOT_DETECTED\",\"message\":\"Check wiring: SDA=5, SCK=18, MOSI=23, MISO=19, RST=22\"}");
    beepError();
    while (true) {
      digitalWrite(RED_LED, HIGH); delay(100);
      digitalWrite(RED_LED, LOW);  delay(100);
    }
  }

  // System ready — green LED on
  Serial.println("{\"status\":\"READY\",\"device\":\"" DEVICE_ID "\",\"firmware\":\"3.0\",\"mode\":\"manual_entry\"}");
  beepReady();
  digitalWrite(GREEN_LED, HIGH);
}

// ══════════════════════════════════════════════════════════
//  HELPER: Convert UID bytes to uppercase hex string
// ══════════════════════════════════════════════════════════
String getUIDString(MFRC522::Uid *uid) {
  String uidStr = "";
  for (byte i = 0; i < uid->size; i++) {
    if (uid->uidByte[i] < 0x10) uidStr += "0";
    uidStr += String(uid->uidByte[i], HEX);
  }
  uidStr.toUpperCase();
  return uidStr;
}

// ══════════════════════════════════════════════════════════
//  MAIN LOOP
// ══════════════════════════════════════════════════════════
void loop() {
  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial())   return;

  String currentUID   = getUIDString(&rfid.uid);
  unsigned long now    = millis();

  // Debounce: ignore same card within cooldown
  if (currentUID == lastUID && (now - lastReadTime) < READ_COOLDOWN_MS) {
    rfid.PICC_HaltA();
    rfid.PCD_StopCrypto1();
    return;
  }

  lastUID      = currentUID;
  lastReadTime = now;
  scanCount++;

  // ── Visual + Audio feedback ────────────────────────────
  digitalWrite(GREEN_LED, LOW);
  beepSuccess();
  digitalWrite(GREEN_LED, HIGH);

  // ── Send UID-only payload (manual mode) ────────────────
  // Kiosk will prompt user to type in vitals after receiving this
  Serial.print("{\"uid\":\"");
  Serial.print(currentUID);
  Serial.print("\",\"mode\":\"manual\"");
  Serial.print(",\"device\":\"" DEVICE_ID "\"");
  Serial.print(",\"scan_number\":");
  Serial.print(scanCount);
  Serial.println("}");

  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
}
