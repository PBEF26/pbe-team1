# Platform Integration Outcomes (B3) – PBE Team 1

Bloque de gestión de datos del proyecto de **monitorización biométrica remota**: recibe los uplinks LoRaWAN del Sensing Block desde The Things Stack (TTS), los guarda en una base de datos, los muestra al médico con alarmas y permite enviar downlinks (feedback) al paciente.

```
Arduino MKR WAN 1310 ──LoRaWAN──► TTS ──MQTT──► Node-RED ──HTTP──► InfluxDB3 ──SQL──► Grafana
                                   ▲                │
                                   └────MQTT────────┘  (downlinks: manual o automático por alarma)
```

Diagrama completo con los formatos de datos: [`docs/Task1_DataManagementBlock.png`](docs/Task1_DataManagementBlock.png)

## Contenido

| Carpeta / fichero | Qué es |
|---|---|
| `node-red/flows_PBE.json` | Flujos de Node-RED: uplink (MQTT), downlink (MQTT), escritura en InfluxDB3 y entrada HTTP desde Grafana |
| `grafana/grafana_dashboard_PBE.json` | Dashboard "PBE – Monitorización del paciente" (desplegable *Paciente*, 3 paneles + 4 botones de downlink). Formato de export de Grafana 13 (`dashboard.grafana.app/v2`) |
| `grafana/grafana_alert_PBE.yaml` | Regla de alarma "Pulso mínimo bajo" (último minPulse < 60), una instancia por dispositivo |
| `tts/payload_formatter.js` | Payload formatter de TTS (uplink 5 B / downlink por tipos, v4), configurado a nivel de aplicación |
| `tts/payload_formatter_v2_old.js` | Versión anterior (downlink fijo de 4 bytes), sustituida el 25/11 |
| `logs/` | Logs exportados de TTS (Live data) y `LogsOutline.txt` con las horas de cada task |
| `docs/` | Diagrama del bloque (Task 1) y capturas de evidencia (`docs/evidencias/`) |

## Formato de los mensajes

**Uplink – FPort 2 – 5 bytes** (1 byte por valor, 0–255)

| Byte | Campo | Ejemplo `01 56 69 3D 0A` |
|---|---|---|
| 0 | `msgtype` | 1 (estadísticas de pulso) |
| 1 | `avrgPulse` (BPM) | 86 |
| 2 | `maxPulse` (BPM) | 105 |
| 3 | `minPulse` (BPM) | 61 |
| 4 | `stdPulse` (BPM) | 10 |

**Downlink – FPort 1 – por tipos (v3 25/11, v4 28/11)**

El primer byte indica el tipo de mensaje y cada tipo lleva solo datos útiles para el paciente o el médico.

*Tipo 1 · Mensaje médico al paciente (3 bytes):* `01 EE AA` (estado + qué hacer)

| Byte | Campo | Codificación |
|---|---|---|
| 0 | `msgType` | 1 |
| 1 | `healthReport` (estado) | 0 = GOOD, 1 = STABLE, 2 = WARNING, 3 = CRITICAL |
| 2 | `action` (qué hacer) | 0 = NONE, 1 = REST, 2 = TAKE MEDICATION, 3 = REPEAT MEASUREMENT, 4 = VISIT DOCTOR, 5 = CALL 112 |

*Tipo 2 · Configuración del seguimiento (4 bytes):* `02 UU LL HH`

| Byte | Campo | Codificación |
|---|---|---|
| 0 | `msgType` | 2 |
| 1 | `updateRate` | minutos entre uplinks (3–255; ≥ 150 s por el Fair Use de TTN) |
| 2 | `alarmMin` | pulso mínimo de alarma local (BPM) |
| 3 | `alarmMax` | pulso máximo de alarma local (BPM) |

Ejemplos: `{"msgType":1,"healthReport":"WARNING","action":"VISIT DOCTOR"}` → `01 02 04` · `{"msgType":2,"updateRate":10,"alarmMin":50,"alarmMax":120}` → `02 0A 32 78`.

Valores no válidos (tipo desconocido, intervalo < 3 min, `alarmMin ≥ alarmMax`…) los rechaza el `encodeDownlink` y TTS no envía el downlink.

*Por qué este diseño:* la versión anterior enviaba siempre 4 campos (incluido `samplingRate`), aunque solo uno fuera relevante. Se eliminó `samplingRate` (parámetro técnico que no decide el médico) y se añadieron la acción recomendada y los umbrales personalizados, que la Raspberry puede usar para avisar al paciente localmente aunque no haya conexión. En la v4 se separó el **estado** (cómo está) de la **acción** (qué hacer): `VISIT DOCTOR` pasó a ser una acción.

## Versiones utilizadas

- The Things Stack Sandbox v3.37 (cluster `eu1.cloud.thethings.network`)
- Node-RED 4.x sobre Node.js LTS (Windows 11)
- InfluxDB 3 Core 3.12.2 (Windows, almacenamiento en fichero)
- Grafana OSS 13.x (Windows)

Despliegue **local** (on-premises) en un portátil del equipo, como en la guía de la asignatura `NodeRed_InfluxDB_GrafanaIntegration_LocallDeployment_F26`.

## Cómo replicarlo

### 1. TTS: API key para MQTT
En la aplicación `pbe-team1-2026` → **Integrations → MQTT** → *Generate new API key*. Datos de conexión:
- Servidor `eu1.cloud.thethings.network`, puerto `1883`, MQTT v3.1.1
- Usuario `pbe-team1-2026@ttn`, contraseña = API key
- Topic uplink: `v3/pbe-team1-2026@ttn/devices/+/up`
- Topic downlink: `v3/pbe-team1-2026@ttn/devices/pbe-team1-arduino/down/push`

El payload formatter de `tts/payload_formatter.js` debe estar configurado en el dispositivo (*Payload formatters → Custom Javascript*).

### 2. InfluxDB3
```
cd C:\influxdb3
influxdb3.exe serve --node-id loranode --object-store file --data-dir C:\influxdb3\data
```
En otra consola:
```
influxdb3.exe create token --admin          (guardar el token apiv3_...)
set INFLUXDB3_AUTH_TOKEN=apiv3_...
influxdb3.exe create database pbe_lora_data
```

### 3. Node-RED
```
npm install -g --unsafe-perm node-red
node-red
```
1. Abrir `http://127.0.0.1:1880` → ☰ → **Gestionar paleta → Instalar** → `node-red-contrib-influxdb3`. Después reiniciar Node-RED (Ctrl+C y `node-red`).
2. Para que el botón de Grafana pueda llamar a Node-RED (CORS), en el `settings.js` de Node-RED (la ruta aparece al arrancar, línea *Settings file*) descomentar:
   ```js
   httpNodeCors: {
       origin: "*",
       methods: "GET,PUT,POST,DELETE"
   },
   ```
   y reiniciar Node-RED.
3. ☰ → **Importar** → `node-red/flows_PBE.json`. Las credenciales **no** se exportan; hay que volver a introducirlas:
   - Nodo de configuración **TTS** (mqtt-broker) → pestaña *Seguridad*: usuario y API key de TTS.
   - Nodo de configuración **LOCAL_INFLUXDB** (influxdb3-config) → token de InfluxDB3 (host `http://localhost:8181`, base de datos `pbe_lora_data`).
4. Pulsar **Instanciar**.

Flujos incluidos:
- `Uplink TTS → Extraer decoded_payload → debug 1`: muestra los valores recibidos.
- `Uplink TTS → Prepare InfluxDB payload → influxdb3 write → debug 2`: guarda cada uplink en la tabla `tts_lora_uplink_data` (tags `device_id`, `application_id`, `dev_eui`, `dev_addr`; fields con los 5 valores del pulso + `f_port`, `sf`, `bandwidth`, `rx_gws`, `gw1_id`, `gw1_rssi`, `gw1_snr`, `gw1_channel_rssi`), con la hora de recepción LoRa.
- `Feedback médico (inject) → Construir downlink → Downlink TTS`: mensaje médico manual (tipo 1).
- `Configuración seguimiento (inject) → Construir downlink → Downlink TTS`: configuración manual (tipo 2).
- `Grafana downlink (http in POST /grafana-trigger) → Construir downlink → Downlink TTS` (+ `http response`): downlink enviado desde el botón de Grafana.
- `Uplink TTS → Alarma → downlink → Downlink TTS`: downlink automático cuando `minPulse < 60` (ver "Gestión de los downlinks").

Nota: el contador de "un aviso por hora" se guarda **por dispositivo** en la memoria de Node-RED (`context`); se reinicia al reiniciar Node-RED o al hacer *Deploy* de esa función.

Varios dispositivos: el nodo *Downlink TTS* tiene el **topic vacío**; cada función pone `msg.topic = v3/pbe-team1-2026@ttn/devices/<device_id>/down/push`. La alarma usa el `device_id` del uplink; *Construir downlink* usa el campo `device` del mensaje (botones de Grafana) o, si no lo lleva (inject), `pbe-team1-arduino`.

### 4. Grafana
1. Instalar Grafana OSS y abrir `http://localhost:3000` (admin/admin la primera vez).
2. **Connections → Data sources → InfluxDB**: Query language **SQL**, URL `http://localhost:8181`, Database `pbe_lora_data`, Token, *Insecure Connection* activado.
3. **Dashboards → New → Import** → `grafana/grafana_dashboard_PBE.json` (seleccionar el data source anterior). Incluye la variable `paciente` (Query: `SELECT DISTINCT device_id FROM tts_lora_uplink_data`) que se muestra como desplegable *Paciente*.
4. **Alerting → Alert rules → Import** (o crear a mano) con `grafana/grafana_alert_PBE.yaml`: último `minPulse` **de cada dispositivo** en los últimos 15 min < 60 → *Firing*; evaluación cada 1 min; sin datos → Normal. La consulta devuelve una fila por `device_id` (con `ROW_NUMBER() … PARTITION BY device_id`) y Grafana crea una instancia de alerta por dispositivo, con la etiqueta `device_id`.

Paneles del dashboard (todos leen la tabla `tts_lora_uplink_data` filtrando `device_id = '${paciente}'`):
- *Pulso del paciente (BPM)*: evolución de `avrgPulse`, `maxPulse` y `minPulse`.
- *Último pulso medio*: último `avrgPulse` (verde 60–100, rojo < 60, naranja > 100).
- *Últimos mensajes recibidos*: tabla con los 20 últimos uplinks (pulso + datos de radio).
- *Mensaje del médico*: panel **Canvas** con 4 botones que hacen `POST http://127.0.0.1:1880/grafana-trigger` (JSON), como en la guía de la asignatura:

  | Botón | Payload | Downlink |
  |---|---|---|
  | VISIT DOCTOR | `{"device":"${paciente}","msgType":1,"healthReport":"WARNING","action":"VISIT DOCTOR"}` | `01 02 04` |
  | ALL GOOD | `{"device":"${paciente}","msgType":1,"healthReport":"GOOD","action":"NONE"}` | `01 00 00` |
  | REST | `{"device":"${paciente}","msgType":1,"healthReport":"STABLE","action":"REST"}` | `01 01 01` |
  | TAKE MEDICATION | `{"device":"${paciente}","msgType":1,"healthReport":"STABLE","action":"TAKE MEDICATION"}` | `01 01 02` |

  Grafana sustituye `${paciente}` por el dispositivo elegido en el desplegable, y el downlink va a ese dispositivo.

### 5. Prueba sin hardware
En TTS → dispositivo → **Messaging → Simulate uplink**, FPort `2`:
- `01 4B 5F 41 08` → pulso normal (alarma en Normal)
- `01 40 4B 37 04` → minPulse 55 (alarma en Firing)

Comprobar: debug de Node-RED (debug 1 y debug 2), dashboard de Grafana y estado de la alarma (esperar 1–2 min entre uplinks, porque la alarma se evalúa cada minuto). Para ver el contenido de la tabla:
```
curl "http://127.0.0.1:8181/api/v3/query_sql?db=pbe_lora_data&q=SELECT%20*%20FROM%20tts_lora_uplink_data&format=csv" -H "Authorization: Bearer %INFLUXDB3_AUTH_TOKEN%"
```
Pulsar los botones de Grafana → en TTS (Live data) aparecen los downlinks `01 02 04`, `01 00 00`, `01 01 01` y `01 01 02` por FPort 1 (`logs/app_2026-12-02_botones_grafana.json`).

### 6. Prueba con hardware real (02/12)
Arduino MKR WAN 1310 con el sketch `LoraRPiBridge_PBE_v2` conectado al portátil; desde el Monitor Serie (9600 baud) se escribe la línea que normalmente envía la Raspberry:
- `1,64,75,55,4` → uplink real `01 40 4B 37 04` → la alarma de Node-RED genera `01 02 03`.
- `1,60,72,45,6` → uplink real `01 3C 48 2D 06` → la alarma (situación peor) genera `01 02 04`.
- En el siguiente uplink, el Arduino imprime `DOWNLINK 01 02 04` (Clase A: el downlink baja tras un uplink).
- Uplinks a 3 min de distancia; el ADR bajó el SF de 12 a 7 (airtime de 1,32 s a 0,05 s).
- Si quedan downlinks antiguos en la cola de TTS, se entregan antes (uno por uplink): se puede vaciar con *Messaging → Downlink → Replace downlink queue*.
- Log: `logs/app_2026-12-02_arduino_real_alarma.json`.
- Después, con el Arduino conectado a la Raspberry: botón TAKE MEDICATION de Grafana → `01 01 02` → la Raspberry muestra `DOWNLINK 01 01 02` tras su uplink `01 4B 5F 41 08`. Log: `logs/app_2026-12-02_downlink_hasta_rpi.json`, captura `docs/evidencias/Task5_rpi_downlink_take_medication_02_12.png`.

### 7. Varios dispositivos (03/12)
La profesora nos dio un segundo Arduino para comprobar qué pasa con más de un dispositivo. Se registró en TTS como `pbe-team1-arduino2` (misma aplicación, mismo JoinEUI, AppKey propia; sketch igual con otro `arduino_secrets.h`). Join y primer uplink real el 02/12.

**Antes del arreglo** (uplinks simulados de los dos dispositivos, `logs/app_2026-12-03_multidispositivo_antes.json`):
- El dispositivo 2 llegaba sin `decoded_payload`: el formatter estaba solo en el dispositivo 1 → se movió a la **aplicación**.
- La alarma de un uplink del **dispositivo 2** (minPulse 45) ponía el `01 02 04` en la cola del **dispositivo 1** (topic fijo en el nodo *Downlink TTS*).
- Grafana mezclaba los dos pacientes (gráfica, último pulso y tabla) y la alerta no decía de quién era.

**Arreglo:** downlink al dispositivo que corresponde (`msg.topic`), memoria de la alarma por dispositivo, desplegable *Paciente* en Grafana usado por los paneles y los botones, y alerta con una instancia por `device_id`.

**Después del arreglo** (`logs/app_2026-12-03_multidispositivo_despues.json`): la alarma del dispositivo 2 va a su cola; los botones van al paciente elegido; la alerta muestra `pbe-team1-arduino2` *Alerting* y `pbe-team1-arduino` *Normal*. Capturas `docs/evidencias/Task5_multidispositivo_*_03_12.png`.

Pendiente: probarlo con los dos Arduinos reales en el laboratorio (recepción del downlink por radio en cada uno).

## Gestión de los downlinks

- **Manual desde Grafana:** 4 botones del panel "Mensaje del médico" (VISIT DOCTOR, ALL GOOD, REST, TAKE MEDICATION), con mensajes que el médico decide según su criterio; la alarma automática solo cubre el pulso mínimo bajo.
- **Manual desde Node-RED:** los nodos *inject* "Feedback médico" (tipo 1) y "Configuración seguimiento" (tipo 2).
- **Automático (Task 5):** la función *Alarma → downlink* de Node-RED elige el mensaje según la gravedad del `minPulse` recibido:

| minPulse | Downlink | Mensaje |
|---|---|---|
| ≥ 60 | — | no se envía nada |
| 50–59 | `01 02 03` | WARNING + REPEAT MEASUREMENT |
| 40–49 | `01 02 04` | WARNING + VISIT DOCTOR |
| < 40 | `01 03 05` | CRITICAL + CALL 112 |

  Como máximo un aviso por hora (límite de downlinks de TTN), salvo que la situación empeore, en cuyo caso se avisa enseguida. Validado el 28/11 (`logs/app_2026-11-28_alarma_gravedad.json`); versiones anteriores en `logs/app_2026-11-25_*.json`.

## Uso de IA

Se ha usado **Claude (Anthropic)** como asistente. Detalle por elemento:

| Elemento | Origen |
|---|---|
| Configuración MQTT (servidor, topics), función *Extraer decoded_payload*, comandos de InfluxDB3, data source de Grafana | Transparencias de la asignatura + documentación oficial (TTS, InfluxDB, Grafana) |
| Función *Construir downlink* | Código de la guía de la asignatura (solo cambia `f_port` a 1) |
| Valores de los inject y payload del botón de Grafana | IA (formato v4 diseñado por el equipo) |
| Función *Prepare InfluxDB payload* + nodo `influxdb3 write` | Código de la guía de la asignatura, con 3 correcciones propuestas por la IA: `dev_addr` se lee de `end_device_ids`, `gateways_ids` → `gateway_ids`, y `rx_gws > 1` → `rx_gws >= 1` (con un solo gateway no se guardaban los datos de radio) |
| Nodo *http in* `/grafana-trigger` y botón Canvas de Grafana | Guía de la asignatura (diapositivas de integración de downlinks en Grafana) |
| Nodo *http response* y ajuste `httpNodeCors` en `settings.js` | IA, según la documentación oficial de Node-RED (para resolver el error de CORS del botón) |
| Consultas SQL de los paneles de Grafana y configuración de la regla de alarma | IA (la alarma `minPulse < 60` la propone la guía) |
| Función *Alarma → downlink* (downlink automático) | IA |
| Diagrama del Task 1 | IA |
| Payload formatter de TTS | v1 Equipo (Bruno); v2 corrección con ayuda de IA; v3 (downlink por tipos) escrito con IA a partir del diseño acordado por el equipo |
| Varios dispositivos (03/12): cambios en *Alarma → downlink* y *Construir downlink* (topic por dispositivo, memoria por dispositivo), consulta de la variable *Paciente*, filtro `device_id` en los paneles, campo `device` en los botones y consulta de la alerta por dispositivo | IA. Detección del problema, registro del segundo dispositivo, configuración en Grafana/TTS y pruebas: equipo |

Todo el despliegue (instalación, configuración de TTS y credenciales), las pruebas y la validación con los logs de TTS los ha hecho el equipo.
