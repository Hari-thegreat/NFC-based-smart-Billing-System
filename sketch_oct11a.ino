#include <SPI.h>
#include <MFRC522.h>

#define RST_PIN 9
#define SS_PIN 10

MFRC522 mfrc522(SS_PIN, RST_PIN);

MFRC522::MIFARE_Key key;
String serialInput = "";

void setup() {
  Serial.begin(9600);
  SPI.begin();
  mfrc522.PCD_Init();
  Serial.println("RFID Ready. Send w:\"yourdata\" to write.");
  
  // Set default key (factory key A = FF FF FF FF FF FF)
  for (byte i = 0; i < 6; i++) key.keyByte[i] = 0xFF;
}

void loop() {
  // Serial input handling
  if (Serial.available()) {
    serialInput = Serial.readStringUntil('\n');
    serialInput.trim();
    if (serialInput.startsWith("w:")) {
      String data = serialInput.substring(2);
      data.trim();
      writeToCard(data);
    }
  }

  // Always check if a card is present and read
  if (mfrc522.PICC_IsNewCardPresent() && mfrc522.PICC_ReadCardSerial()) {
    String content = readFromCard();
    Serial.print("Read from card: ");
    Serial.println(content);
    mfrc522.PICC_HaltA();
    mfrc522.PCD_StopCrypto1();
  }
}

void writeToCard(String data) {
  Serial.println("Waiting for card to write...");
  while (!mfrc522.PICC_IsNewCardPresent() || !mfrc522.PICC_ReadCardSerial());

  byte block = 4; // Safe writable block
  byte buffer[16];
  byte size = 16;

  // Convert string to fixed 16-byte buffer
  memset(buffer, 0, 16);
  data.getBytes(buffer, 16);

  // Authenticate sector 1
  if (mfrc522.PCD_Authenticate(MFRC522::PICC_CMD_MF_AUTH_KEY_A, block, &key, &(mfrc522.uid)) != MFRC522::STATUS_OK) {
    Serial.println("Auth failed for write.");
    return;
  }

  // Write block
  MFRC522::StatusCode status = mfrc522.MIFARE_Write(block, buffer, 16);
  if (status == MFRC522::STATUS_OK) {
    Serial.println("Write success!");
  } else {
    Serial.print("Write failed: ");
    Serial.println(mfrc522.GetStatusCodeName(status));
  }

  mfrc522.PICC_HaltA();
  mfrc522.PCD_StopCrypto1();
}

String readFromCard() {
  byte block = 4;
  byte buffer[18];
  byte size = sizeof(buffer);

  // Authenticate
  if (mfrc522.PCD_Authenticate(MFRC522::PICC_CMD_MF_AUTH_KEY_A, block, &key, &(mfrc522.uid)) != MFRC522::STATUS_OK) {
    return "Auth failed for read.";
  }

  // Read
  if (mfrc522.MIFARE_Read(block, buffer, &size) != MFRC522::STATUS_OK) {
    return "Read failed.";
  }

  // Convert to string
  String data = "";
  for (int i = 0; i < 16; i++) {
    if (buffer[i] != 0) data += (char)buffer[i];
  }
  return data;
}