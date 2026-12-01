"""Prototip B2: BITalino ECG -> Raspberry -> Arduino MKR1310 -> LoRaWAN.

Reconstruccio de la versio mostrada i provada el 25-11-2026.
No representa un producte final ni un dispositiu de monitoratge clinic.

Aportacions: implementacio i proves de l'equip G12, amb assistencia
substancial d'IA (ChatGPT) en generacio/depuracio de codi i documentacio.
La validacio dels pics R i la robustesa de les connexions son pendents.
"""

import threading
import queue
from datetime import datetime
from pathlib import Path

import numpy as np
from bitalino import BITalino

from processament_biometric import processar_ecg
from comunicacio_arduino import preparar_missatge
from comunicacio_persistent import ComunicacioPersistent

# Configuracio efectiva de la sessio del 25-11-2026
MAC_BITALINO = "98:D3:21:FC:8C:30"
FS = 1000
CANAL_ECG = 1             # Canal BITalino A2
MOSTRES_BLOC = 1000       # Lectures d'1 segon a 1000 Hz (nominal)
FINESTRA_SEGONS = 120
MOSTRES_FINESTRA = FS * FINESTRA_SEGONS
TIPUS_MISSATGE = 1
ENVIAR_LORAWAN = True

# Controls basics experimentals: no certificats per a ús clinic.
BPM_MIN_ACCEPTABLE = 40
BPM_MAX_ACCEPTABLE = 180
COBERTURA_MINIMA = 0.90

CARPETA_DADES = Path("registres_ecg")
CARPETA_DADES.mkdir(exist_ok=True)
cua_finestres = queue.Queue(maxsize=3)
aturar = threading.Event()


def adquirir_ecg():
    """Fil productor: llegeix BITalino i guarda finestres de 120.000 mostres."""
    dispositiu = None
    iniciat = False
    blocs = []
    mostres_acumulades = 0
    numero_finestra = 0
    sequencia_anterior = None
    finestra_valida = True
    comptador_blocs = 0

    try:
        print("[ECG] Connectant amb BITalino...", flush=True)
        dispositiu = BITalino(MAC_BITALINO)
        dispositiu.start(FS, [CANAL_ECG])
        iniciat = True
        print(f"[ECG] Adquisicio iniciada a {FS} Hz", flush=True)

        while not aturar.is_set():
            dades = dispositiu.read(MOSTRES_BLOC)
            if dades is None or len(dades) == 0:
                raise RuntimeError("El BITalino no retorna mostres")

            # En data[:, 5] hi ha el primer canal analogic seleccionat.
            ecg = np.asarray(dades[:, 5], dtype=np.float64).copy()
            sequencies = np.asarray(dades[:, 0], dtype=np.int64)

            # nSeq fa cicles de 0 a 15; deteccio basica de discontinuïtat.
            if sequencia_anterior is not None:
                esperada = (sequencia_anterior + 1) % 16
                if sequencies[0] != esperada:
                    finestra_valida = False
                    print("[AVIS ECG] Salt de sequencia detectat", flush=True)

            if len(sequencies) > 1:
                esperades = (sequencies[:-1] + 1) % 16
                if np.any(sequencies[1:] != esperades):
                    finestra_valida = False
                    print("[AVIS ECG] Mostres possiblement perdudes", flush=True)

            sequencia_anterior = int(sequencies[-1])
            blocs.append(ecg)
            mostres_acumulades += len(ecg)
            comptador_blocs += 1

            if comptador_blocs % 10 == 0:
                print(f"[ECG] {mostres_acumulades}/{MOSTRES_FINESTRA} "
                      "mostres de la finestra actual", flush=True)

            if mostres_acumulades >= MOSTRES_FINESTRA:
                senyal = np.concatenate(blocs)
                finestra = senyal[:MOSTRES_FINESTRA].copy()
                sobrants = senyal[MOSTRES_FINESTRA:]
                numero_finestra += 1

                # Cua limitada: si el consumidor no dona abast, aturem.
                try:
                    cua_finestres.put(
                        (numero_finestra, finestra, finestra_valida), timeout=2
                    )
                except queue.Full as error:
                    raise RuntimeError(
                        "Cua de finestres plena: processament massa lent"
                    ) from error

                print(f"[ECG] Finestra {numero_finestra} completa", flush=True)
                blocs = [sobrants] if len(sobrants) else []
                mostres_acumulades = len(sobrants)
                finestra_valida = True
                comptador_blocs = 0

    except Exception as error:
        print("[ERROR ADQUISICIO]", repr(error), flush=True)
        aturar.set()
    finally:
        if dispositiu is not None:
            if iniciat:
                try:
                    dispositiu.stop()
                except Exception as error:
                    print("[AVIS] Error aturant BITalino:", error)
            try:
                dispositiu.close()
            except Exception:
                pass
        print("[ECG] Adquisicio finalitzada", flush=True)


def comprovar_qualitat(senyal, locs_R, valida):
    """Controls heuristics per rebutjar resultats evidentment sospitosos."""
    problemes = []
    if not valida:
        problemes.append("Possibles mostres perdudes")
    if len(senyal) != MOSTRES_FINESTRA:
        problemes.append("Longitud incorrecta de la finestra")
    if not np.all(np.isfinite(senyal)):
        problemes.append("Hi ha mostres no numeriques")
    if len(locs_R) < 2:
        problemes.append("Insuficients pics R")
        return problemes, {}

    intervals_rr = np.diff(locs_R) / FS
    bpm_instantanis = 60.0 / intervals_rr
    bpm_min = float(np.min(bpm_instantanis))
    bpm_max = float(np.max(bpm_instantanis))
    temps_cobert = (locs_R[-1] - locs_R[0]) / FS
    cobertura = temps_cobert / FINESTRA_SEGONS
    bpm_global = 60.0 * (len(locs_R) - 1) / temps_cobert

    if bpm_min < BPM_MIN_ACCEPTABLE:
        problemes.append(f"BPM minim sospitos: {bpm_min:.1f}")
    if bpm_max > BPM_MAX_ACCEPTABLE:
        problemes.append(f"BPM maxim sospitos: {bpm_max:.1f}")
    if cobertura < COBERTURA_MINIMA:
        problemes.append(f"Cobertura de pics insuficient: {cobertura * 100:.1f}%")
    if np.std(senyal) < 1:
        problemes.append("Senyal practicament constant")

    return problemes, {
        "bpm_min": bpm_min,
        "bpm_max": bpm_max,
        "bpm_global": float(bpm_global),
        "cobertura": float(cobertura),
        "pics_R": int(len(locs_R)),
    }


def guardar_finestra(numero, senyal, valida, locs_R=None, filtrat=None):
    """Desa dades fisiologiques locals: NO publicar sense anonimitzar/consentir."""
    marca_temps = datetime.now().strftime("%Y%m%d_%H%M%S")
    nom_fitxer = CARPETA_DADES / f"ecg_{marca_temps}_finestra_{numero}.npz"
    if locs_R is None:
        locs_R = np.array([], dtype=int)
    if filtrat is None:
        filtrat = np.array([], dtype=float)
    np.savez_compressed(
        nom_fitxer,
        ecg_raw=senyal, fs=FS, finestra=numero,
        sequencia_valida=valida, pics_R=locs_R, ecg_filtrat=filtrat,
    )
    print(f"[REGISTRE] Guardat: {nom_fitxer}", flush=True)


def processar_finestra(numero, senyal, valida):
    """Processa i guarda una finestra; genera CSV per Arduino si es valida."""
    print(f"\n[PROCESSAMENT] Finestra {numero}", flush=True)
    try:
        estadistiques, pics, locs_R, filtrat = processar_ecg(senyal, FS)
    except Exception as error:
        print("[ERROR PROCESSAMENT]", repr(error), flush=True)
        guardar_finestra(numero, senyal, valida)
        return None

    guardar_finestra(numero, senyal, valida, locs_R, filtrat)
    print(f"[ECG] Pics R detectats: {len(locs_R)}", flush=True)
    print("[ECG] Estadistiques BPM:", estadistiques, flush=True)
    problemes, detalls = comprovar_qualitat(senyal, locs_R, valida)
    print(f"[ECG] BPM global aproximat: "
          f"{detalls.get('bpm_global', 0):.1f}", flush=True)

    if problemes:
        print("[QUALITAT] FINESTRA REBUTJADA", flush=True)
        for problema in problemes:
            print(f"[QUALITAT] - {problema}", flush=True)
        print("[QUALITAT] No s'envien estadistiques", flush=True)
        return None

    print("[QUALITAT] Controls basics superats", flush=True)
    missatge = preparar_missatge(
        TIPUS_MISSATGE, estadistiques["mitjana"],
        estadistiques["max"], estadistiques["min"], estadistiques["std"],
    )
    print(f"[PROCESSAMENT] Missatge: {missatge!r}", flush=True)
    return missatge


def main():
    """Consumidor: processa les finestres i transmet amb USB persistent."""
    comunicacio = ComunicacioPersistent()
    fil_ecg = None
    try:
        print("[SISTEMA] Connectant Arduino...", flush=True)
        comunicacio.connectar()
        fil_ecg = threading.Thread(target=adquirir_ecg, daemon=True)
        fil_ecg.start()
        print("[SISTEMA] Sistema ECG iniciat", flush=True)
        print(f"[SISTEMA] Finestres de {FINESTRA_SEGONS} segons", flush=True)
        while True:
            if aturar.is_set() and cua_finestres.empty():
                raise RuntimeError("Adquisicio ECG interrompuda")
            try:
                numero, senyal, valida = cua_finestres.get(timeout=1)
            except queue.Empty:
                continue

            missatge = processar_finestra(numero, senyal, valida)
            if missatge is None:
                print("[SISTEMA] Finestra no enviada", flush=True)
                continue
            if not ENVIAR_LORAWAN:
                print("[SISTEMA] Enviament LoRaWAN desactivat", flush=True)
                continue
            print("[SISTEMA] Enviant a Arduino...", flush=True)
            comunicacio.enviar(missatge)
            print("[SISTEMA] Enviament completat", flush=True)
    except KeyboardInterrupt:
        print("\n[SISTEMA] Aturada manual", flush=True)
    except Exception as error:
        print("[ERROR SISTEMA]", repr(error), flush=True)
    finally:
        aturar.set()
        if fil_ecg is not None:
            fil_ecg.join(timeout=5)
            if fil_ecg.is_alive():
                print("[AVIS] El fil Bluetooth no ha finalitzat dins del temps previst")
        comunicacio.tancar()
        print("[SISTEMA] Programa finalitzat", flush=True)


if __name__ == "__main__":
    main()
