"""Formats i prova basica de comunicacio USB Raspi <-> Arduino.

Reconstruit a partir de les funcions i logs de la prova del 18-11-2026;
no es una copia byte a byte del fitxer original de la Raspberry.
Part del codi es va elaborar amb suport de ChatGPT i validar al laboratori.
Per a sessions continues el programa principal usa comunicacio_persistent.py.
"""

import time
import serial

PORT = "/dev/ttyACM0"
BAUDRATE = 9600


def preparar_missatge(tipo, media, maxim, minim, desviacio):
    """Prepara una linia CSV acabada en LF: tipus,mitj,max,min,std.

    Cada camp es codifica despres com un byte sense signe (0..255)
    en l'Arduino MKR WAN 1310.
    """
    valors = (tipo, media, maxim, minim, desviacio)
    enters = [int(round(float(valor))) for valor in valors]
    if any(v < 0 or v > 255 for v in enters):
        raise ValueError("Valors fora de rang per a un byte (0..255)")
    return ",".join(str(v) for v in enters) + "\n"


def llegir_linia(arduino):
    """Llegeix i mostra una linia rebuda per USB serial."""
    text = arduino.readline().decode("utf-8", errors="replace").strip()
    if text:
        print("[ARDUINO]", text, flush=True)
    return text


def enviar_missatge(missatge, simulacio=True):
    """Funcio de prova puntual, no adequada per fer uplinks continus.

    Nota: l'sketch documentat emet READY nomes un cop al boot.
    Aquest helper pot esgotar el timeout si l'Arduino ja esta iniciat.
    """
    if simulacio:
        print("[SIMULACIO TX USB]", repr(missatge))
        return True

    with serial.Serial(PORT, BAUDRATE, timeout=1) as arduino:
        print("Esperant que l'Arduino indiqui READY...")
        inici = time.monotonic()
        while time.monotonic() - inici < 90:
            linia = llegir_linia(arduino)
            if linia == "READY":
                break
            if linia.startswith("ERROR"):
                raise RuntimeError(linia)
        else:
            raise TimeoutError("No s'ha rebut READY de l'Arduino")

        print("[RASPBERRY] Arduino preparat")
        dades = (missatge.rstrip("\r\n") + "\n").encode("utf-8")
        arduino.write(dades)
        arduino.flush()
        print("[TX USB]", repr(dades), flush=True)

        inici = time.monotonic()
        while time.monotonic() - inici < 30:
            linia = llegir_linia(arduino)
            if linia.startswith("OK "):
                print("[RASPBERRY] Uplink acceptat per Arduino")
                break
            if linia.startswith("ERROR"):
                raise RuntimeError(linia)
        else:
            raise TimeoutError("Sense confirmacio OK de l'Arduino")

        print("[RASPBERRY] Esperant possible downlink...")
        inici = time.monotonic()
        while time.monotonic() - inici < 15:
            linia = llegir_linia(arduino)
            if linia.startswith("DOWNLINK "):
                print("[RASPBERRY] Downlink rebut:", linia.partition(" ")[2])
                return True
            if linia.startswith("ERROR"):
                raise RuntimeError(linia)
        return True
