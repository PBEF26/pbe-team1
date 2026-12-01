"""Connexio USB persistent de Raspberry a Arduino MKR WAN 1310.

Basat en la versio documentada i provada el 25-11-2026.
Es mantingue obert el port entre dos uplinks consecutius i downlink.
LIMITACIO: la primera connexio encara depen del missatge READY unic
que l'Arduino envia quan acaba el join OTAA.
"""

import serial
import time
from comunicacio_arduino import preparar_missatge

PORT = "/dev/ttyACM0"
BAUDRATE = 9600
INTERVAL = 120
TIMEOUT_READY = 120
TIMEOUT_OK = 30
TIMEOUT_DOWNLINK = 15


class ComunicacioPersistent:
    def __init__(self):
        self.arduino = None

    def connectar(self):
        print("[RASPBERRY] Obrint connexio USB...", flush=True)
        self.arduino = serial.Serial(PORT, BAUDRATE, timeout=1)
        print("[RASPBERRY] Esperant READY...", flush=True)
        inici = time.monotonic()
        while time.monotonic() - inici < TIMEOUT_READY:
            resposta = self.llegir_linia()
            if resposta == "READY":
                print("[RASPBERRY] Arduino preparat", flush=True)
                return
            if resposta.startswith("ERROR"):
                raise RuntimeError(resposta)
        raise TimeoutError("No s'ha rebut READY")

    def llegir_linia(self):
        resposta = self.arduino.readline().decode(
            "utf-8", errors="replace"
        ).strip()
        if resposta:
            print("[ARDUINO]", resposta, flush=True)
        return resposta

    def enviar(self, missatge):
        if self.arduino is None or not self.arduino.is_open:
            raise RuntimeError("Connexio USB no disponible")
        dades = (missatge.rstrip("\r\n") + "\n").encode("utf-8")
        self.arduino.write(dades)
        self.arduino.flush()
        print(f"[TX USB] {dades!r}", flush=True)

        inici = time.monotonic()
        while time.monotonic() - inici < TIMEOUT_OK:
            resposta = self.llegir_linia()
            if resposta.startswith("DOWNLINK "):
                self.processar_downlink(resposta)
            elif resposta.startswith("OK "):
                print("[RASPBERRY] Uplink acceptat", flush=True)
                self.escoltar_downlink()
                return True
            elif resposta.startswith("ERROR"):
                raise RuntimeError(resposta)
        raise TimeoutError("No s'ha rebut confirmacio OK")

    def escoltar_downlink(self):
        print("[RASPBERRY] Escoltant downlink...", flush=True)
        inici = time.monotonic()
        while time.monotonic() - inici < TIMEOUT_DOWNLINK:
            resposta = self.llegir_linia()
            if resposta.startswith("DOWNLINK "):
                self.processar_downlink(resposta)
                return
            if resposta.startswith("ERROR"):
                raise RuntimeError(resposta)
        print("[RASPBERRY] Cap downlink rebut", flush=True)

    def processar_downlink(self, resposta):
        dades = resposta.split(" ", 1)[1].strip()
        print("[RASPBERRY] Downlink rebut:", dades, flush=True)
        # Format d'alarma NOU: proto de 3 bytes [01, estat, accio].
        # Integracio posterior al codi provat: NO validada amb el hardware.
        from interpretar_downlink import interpretar_downlink
        ordre = interpretar_downlink(dades)
        if ordre is None:
            print("[RASPBERRY] Downlink no interpretat (format desconegut)")
        else:
            print("[RASPBERRY] Estat:", ordre["estat"])
            print("[RASPBERRY] Accio (informativa):", ordre["accio"])

    def tancar(self):
        if self.arduino is not None and self.arduino.is_open:
            self.arduino.close()
            print("[RASPBERRY] Connexio USB tancada", flush=True)


def main():
    """Prova amb valors artificials; no es un ECG real."""
    connexio = ComunicacioPersistent()
    try:
        connexio.connectar()
        while True:
            missatge = preparar_missatge(1, 72, 90, 60, 5)
            connexio.enviar(missatge)
            print(f"[RASPBERRY] Proper enviament en {INTERVAL} segons")
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        print("\n[RASPBERRY] Programa aturat per l'usuari")
    except Exception as error:
        print("[ERROR]", error)
    finally:
        connexio.tancar()


if __name__ == "__main__":
    main()
