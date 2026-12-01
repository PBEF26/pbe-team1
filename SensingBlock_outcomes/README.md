# Sensing Block Outcomes (B2) – PBE Equip 1 / Grup 12

Bloc sensor del projecte de **monitoratge biomètric remot**: el BITalino captura l'ECG, la Raspberry Pi 4 el processa i en calcula un resum de pols, i l'Arduino MKR WAN 1310 l'envia per LoRaWAN a The Things Stack (TTS). Els downlinks fan el camí invers fins a la Raspberry.

```
BITalino (ECG, A2, 1000 Hz) --Bluetooth--> Raspberry Pi 4 --USB sèrie 9600--> MKR WAN 1310 --LoRaWAN--> TTS
                                           (finestres de 120 s → 5 valors)        (5 bytes, FPort 2)
                         Raspberry <--USB "DOWNLINK xx xx .."-- MKR WAN 1310 <--LoRaWAN (FPort 1)-- TTS
```

> **Estat del codi (01/12/2026).** Els fitxers Python de `raspberry/` són una **reconstrucció** de les versions provades al laboratori el 18 i el 25/11 (mateixa arquitectura i mateixos missatges), no una còpia literal dels fitxers de la Raspberry, i encara no s'han tornat a executar amb el maquinari. Detalls a `NOTA_CODI_RECONSTRUIT.txt`. A la propera sessió de laboratori se substituiran pels fitxers reals de la Raspberry. El sketch d'Arduino sí és la versió definitiva.

## Contingut

| Fitxer | Què fa |
|---|---|
| `arduino/LoraRPiBridge_PBE_v2/LoraRPiBridge_PBE_v2.ino` | Pont USB ↔ LoRaWAN al MKR WAN 1310: join OTAA, rep `tipus,mitjana,max,min,desv` per USB, envia 5 bytes per FPort 2, respon `OK`/`ERROR`, reenvia els downlinks com `DOWNLINK xx xx …` i respon `READY` a `PING` |
| `raspberry/sistema_pbe.py` | Programa principal: llegeix el BITalino per Bluetooth en un fil, agrupa finestres de 120 s (120.000 mostres), les processa i les envia a l'Arduino |
| `raspberry/processament_biometric.py` | Processament ECG: ADC → mV, filtre Butterworth 5–15 Hz, detecció de pics R (`find_peaks`, distància mínima 0,45 s), BPM = 60/RR i estadístiques (mitjana, màx., mín., std) |
| `raspberry/comunicacio_arduino.py` | Format del missatge CSV cap a l'Arduino i prova bàsica de comunicació USB |
| `raspberry/comunicacio_persistent.py` | Connexió USB persistent amb l'Arduino: espera `READY`, envia, llegeix `OK`/`ERROR` i escolta downlinks |
| `raspberry/interpretar_downlink.py` | Tradueix un downlink de 3 bytes `01 EE AA` a estat i acció (p. ex. `01 02 04` → WARNING + VISIT DOCTOR) |
| `raspberry/requirements.txt` | Dependències (sense versions fixades; es substituirà pel `pip freeze` real) |

## Formats

**Uplink (FPort 2, 5 bytes):** `msgtype, avrgPulse, maxPulse, minPulse, stdPulse` (1 byte cadascun, 0–255). Exemple real del 25/11: `01 33 84 29 0E` = mitjana 51, màx. 132, mín. 41, std 14.

**Downlink (FPort 1):** el primer byte és el tipus.
- Tipus 1, missatge mèdic (3 bytes): `01 EE AA` → estat (0 GOOD, 1 STABLE, 2 WARNING, 3 CRITICAL) i acció (0 NONE, 1 REST, 2 TAKE MEDICATION, 3 REPEAT MEASUREMENT, 4 VISIT DOCTOR, 5 CALL 112).
- Tipus 2, configuració (4 bytes): `02 UU LL HH` → interval en minuts (3–255) i llindars d'alarma (encara no s'aplica a la Raspberry).

## Com replicar-ho

**Arduino**
1. Arduino IDE amb la placa *Arduino SAMD (MKR WAN 1310)* i la llibreria **MKRWAN**.
2. Crear `arduino_secrets.h` al costat del `.ino` a partir de `arduino_secrets.h.example` (AppEUI i AppKey del dispositiu a TTS). No es puja a GitHub.
3. Carregar el sketch. Al Monitor Sèrie (9600 baud, final de línia `\n`) ha d'aparèixer `READY`; enviar `1,72,90,60,5` ha de respondre `OK 01 48 5A 3C 05`.

**Raspberry Pi 4 (Raspberry Pi OS)**
```
python3 -m venv .venv && source .venv/bin/activate
pip install -r raspberry/requirements.txt
cd raspberry
python sistema_pbe.py
```
- MAC del BITalino a `sistema_pbe.py` (`MAC_BITALINO`), port de l'Arduino a `comunicacio_*.py` (`/dev/ttyACM0`).
- Les finestres es guarden a `registres_ecg/` (`.npz`, no es pugen a GitHub).

## Proves i evidències
- 18/11: comunicació USB Raspberry ↔ Arduino (`READY`, `OK 01 56 69 3D 0A`, `DOWNLINK`) i recepció a TTS.
- 25/11: cadena completa amb ECG real: 98 pics R en 120 s → `1,51,132,41,14` → `OK 01 33 84 29 0E` → rebut a TTS per 4 gateways (SF12).
- Logs de TTS i captures al ZIP de l'Outcome B2.

## Limitacions conegudes
- El detector de pics R és preliminar: el màxim de 132 BPM coincideix amb el límit de 0,45 s entre pics (pic fals probable) i els mínims baixos indiquen batecs no detectats.
- Amb SF12, un uplink cada 120 s supera el Fair Use de TTN; en funcionament real l'interval ha de ser més llarg (`updateRate`, 10 min per defecte).
- No és un dispositiu mèdic: els missatges són de demostració.

## Ús d'IA
- **ChatGPT (OpenAI):** suport en la generació, adaptació i depuració del codi Python de la Raspberry (indicat a la capçalera de cada fitxer).
- **Claude (Anthropic):** parts del sketch d'Arduino (respostes `OK`/`ERROR`/`READY`/`DOWNLINK` i `PING`, marcades a la capçalera), versió base de `interpretar_downlink` i aquest README.
- L'equip ha decidit l'arquitectura i els formats, ha fet les proves amb el maquinari i ha revisat el codi.
