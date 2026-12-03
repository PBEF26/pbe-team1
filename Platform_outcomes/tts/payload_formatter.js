// Payload formatter de la aplicación pbe-team1-2026 (TTS: Applications > pbe-team1-2026 > Payload formatters).
// Desde el 03/12 está a nivel de APLICACIÓN para que sirva a todos los dispositivos (antes solo en pbe-team1-arduino).
// Uplink  (FPort 2): resumen ECG de 5 bytes -> msgtype, avrgPulse, maxPulse, minPulse, stdPulse
// Downlink (FPort 1), v3 (25/11/2026): el primer byte indica el tipo de mensaje
//   Tipo 1 - Mensaje medico al paciente (3 bytes): 01 EE AA
//            EE = healthReport (estado), AA = action (que hacer)
//   Tipo 2 - Configuracion del seguimiento (4 bytes): 02 UU LL HH
//            UU = updateRate (minutos, 3-255), LL = alarmMin (BPM), HH = alarmMax (BPM)
// Historial: v1 (21/10, Bruno). v2 (28/10): decodeDownlink corregido.
//            v3 (25/11): downlink por tipos, solo datos utiles (sin samplingRate). [Cambio hecho con IA]
//            v4 (28/11): estado y accion separados (VISIT DOCTOR pasa a ser una accion). [Cambio hecho con IA]

// ===================== Pestaña Uplink =====================
function decodeUplink(input) {
  return {
    data: {
      msgtype:   input.bytes[0],
      avrgPulse: input.bytes[1],
      maxPulse:  input.bytes[2],
      minPulse:  input.bytes[3],
      stdPulse:  input.bytes[4]
    },
    warnings: [],
    errors: []
  };
}

// ===================== Pestaña Downlink =====================
var HEALTH_STATES = ["GOOD", "STABLE", "WARNING", "CRITICAL"];
var ACTIONS = ["NONE", "REST", "TAKE MEDICATION", "REPEAT MEASUREMENT", "VISIT DOCTOR", "CALL 112"];

function encodeDownlink(input) {
  var d = input.data;
  if (d.msgType === 1) {
    var h = HEALTH_STATES.indexOf(d.healthReport);
    var a = ACTIONS.indexOf(d.action || "NONE");
    if (h < 0 || a < 0) {
      return { errors: ["healthReport o action no valido"] };
    }
    return { bytes: [1, h, a], fPort: 1, warnings: [], errors: [] };
  }
  if (d.msgType === 2) {
    var u = d.updateRate, lo = d.alarmMin, hi = d.alarmMax;
    if (!(u >= 3 && u <= 255) || !(lo >= 0 && lo <= 255) || !(hi >= 0 && hi <= 255) || lo >= hi) {
      return { errors: ["updateRate (3-255 min) o umbrales (0-255, alarmMin < alarmMax) no validos"] };
    }
    return { bytes: [2, u, lo, hi], fPort: 1, warnings: [], errors: [] };
  }
  return { errors: ["msgType debe ser 1 (mensaje medico) o 2 (configuracion)"] };
}

function decodeDownlink(input) {
  var b = input.bytes;
  if (b[0] === 1 && b.length === 3) {
    return { data: { msgType: 1, healthReport: HEALTH_STATES[b[1]], action: ACTIONS[b[2]] }, warnings: [], errors: [] };
  }
  if (b[0] === 2 && b.length === 4) {
    return { data: { msgType: 2, updateRate: b[1], alarmMin: b[2], alarmMax: b[3] }, warnings: [], errors: [] };
  }
  return { data: {}, warnings: [], errors: ["tipo de downlink desconocido"] };
}
