/*
  LoraRPiBridge_PBE.ino  -  PBE Team 1 (AP16)  -  v2 (25/11/2026)
  Adaptado del ejemplo LoraSendAndReceive de la libreria MKRWAN.
  v2: comando PING (respuesta READY) para que la Raspberry pueda comprobar
      que el Arduino esta listo sin tener que reiniciarlo. [Cambio hecho con IA]

  Que hace:
    1. Se une a la red (OTAA) y escribe "READY" por el puerto USB.
    2. Espera una linea de texto por el USB (desde la Raspberry Pi o el Monitor Serie)
       con 5 numeros separados por comas:  tipo,media,max,min,desv   (ej: 1,72,90,60,5)
    3. Convierte los 5 numeros en 5 bytes y los envia por LoRaWAN (FPort 2).
       En TTS el payload formatter los traduce a msgtype, avrgPulse, maxPulse, minPulse, stdPulse.
    4. Responde por el USB:  "OK 01 48 5A 3C 05"  o  "ERROR ..."
    5. Si llega un downlink, lo escribe como "DOWNLINK xx xx ..."
    6. Si recibe la linea "PING", responde "READY" (ya esta unido a la red).

  Monitor Serie / Raspberry: 9600 baudios, fin de linea "\n".
  Cada numero debe estar entre 0 y 255 (1 byte).
*/

#include <MKRWAN.h>
#include "arduino_secrets.h"   // SECRET_APP_EUI y SECRET_APP_KEY (no se sube a GitHub)

LoRaModem modem;

const int NUM_BYTES = 5;

void setup() {
  Serial.begin(9600);
  while (!Serial);                       // espera a que la Raspberry (o el PC) abra el puerto

  if (!modem.begin(EU868)) {
    Serial.println("ERROR modulo LoRa no iniciado");
    while (1) {}
  }
  if (!modem.joinOTAA(SECRET_APP_EUI, SECRET_APP_KEY)) {
    Serial.println("ERROR join fallido (acercar al gateway y reiniciar)");
    while (1) {}
  }
  modem.setADR(true);                    // velocidad automatica (como en el B1)
  modem.setPort(2);                      // mismo FPort que espera el formatter
  Serial.println("READY");
}

// Convierte "1,72,90,60,5" en 5 bytes. Devuelve false si el formato no es correcto.
bool parseLine(String line, uint8_t out[]) {
  int count = 0, start = 0;
  line.trim();
  while (true) {
    int comma = line.indexOf(',', start);
    String part = (comma == -1) ? line.substring(start) : line.substring(start, comma);
    part.trim();
    if (part.length() == 0 || part.length() > 3) return false;
    for (unsigned int i = 0; i < part.length(); i++) {
      if (!isDigit(part[i])) return false;
    }
    long v = part.toInt();
    if (v > 255 || count >= NUM_BYTES) return false;   // valor fuera de rango o mas de 5 numeros
    out[count++] = (uint8_t)v;
    if (comma == -1) break;
    start = comma + 1;
  }
  return count == NUM_BYTES;                            // exactamente 5 numeros
}

void printHex(const uint8_t *b, int n) {
  for (int i = 0; i < n; i++) {
    if (b[i] < 0x10) Serial.print('0');
    Serial.print(b[i], HEX);
    if (i < n - 1) Serial.print(' ');
  }
}

void loop() {
  if (Serial.available()) {
    String line = Serial.readStringUntil('\n');
    line.trim();
    if (line.equalsIgnoreCase("PING")) {   // v2: la Raspberry pregunta si estamos listos
      Serial.println("READY");             // (solo llegamos aqui despues del join)
    } else if (line.length() > 0) {
      uint8_t payload[NUM_BYTES];
      if (!parseLine(line, payload)) {
        Serial.println("ERROR formato (se esperan 5 numeros 0-255 separados por comas)");
      } else {
        modem.beginPacket();
        modem.write(payload, NUM_BYTES);
        int err = modem.endPacket(false);  // no confirmado: ahorra downlinks del Sandbox
        if (err > 0) {
          Serial.print("OK ");
          printHex(payload, NUM_BYTES);
          Serial.println();
        } else {
          Serial.println("ERROR envio (espera unos segundos: duty cycle)");
        }
      }
    }
  }

  // Downlinks: llegan justo despues de un uplink (clase A)
  if (modem.available()) {
    uint8_t rx[64];
    int n = 0;
    while (modem.available() && n < 64) rx[n++] = (uint8_t)modem.read();
    Serial.print("DOWNLINK ");
    printHex(rx, n);
    Serial.println();
  }
}
