"""Processament ECG local del prototip PBE.

Reconstruccio de la versio documentada en proves del 18 i 25-11-2026.
Inclou assistencia d'IA (ChatGPT); revisio i proves de l'equip PBE G12.
IMPORTANT: detector de pics preliminar, sense validacio clinica.
"""

import numpy as np
from scipy.signal import butter, filtfilt, find_peaks


def processar_ecg(senyal_ecg_brut, fs):
    """Retorna estadistiques BPM, valors i posicions dels pics R i ECG filtrat.

    Parameters
    ----------
    senyal_ecg_brut : array-like
        Mostres raw A2 de BITalino (ADC de 10 bits).
    fs : int
        Freq. de mostreig en mostres/segon (1000 en la prova integrada).

    Notes
    -----
    La deteccio simple de pics pot donar falsos positius/negatius.
    Qualsevol valor BPM s'ha de contrastar amb el senyal real.
    """
    senyal = np.asarray(senyal_ecg_brut, dtype=float)
    if fs <= 30 or len(senyal) < 30:
        raise ValueError("Frequencia o nombre de mostres insuficient")
    if not np.all(np.isfinite(senyal)):
        raise ValueError("Mostres ECG no finites")

    # Conversio RAW -> mV utilitzada a les proves; revisable segons hardware.
    senyal_mv = (senyal / 1024.0 - 0.5) * (3.3 / 1100.0) * 1000.0

    # Banda de filtratge per ressaltar components associats als complexos QRS.
    b, a = butter(2, [5 / (fs / 2), 15 / (fs / 2)], btype="band")
    senyal_filtrat = filtfilt(b, a, senyal_mv)

    distancia_min = int(0.45 * fs)
    alcada_min = 1.5 * np.std(senyal_filtrat)
    locs_R, _ = find_peaks(
        senyal_filtrat,
        distance=distancia_min,
        height=alcada_min,
    )
    pics_R = senyal_filtrat[locs_R]

    if len(locs_R) < 2:
        raise ValueError("No s'han detectat prou pics R")

    intervals_RR = np.diff(locs_R) / fs
    bpm_instantanis = 60.0 / intervals_RR

    stats = {
        "mitjana": float(np.mean(bpm_instantanis)),
        "max": float(np.max(bpm_instantanis)),
        "min": float(np.min(bpm_instantanis)),
        "std": (
            float(np.std(bpm_instantanis, ddof=1))
            if len(bpm_instantanis) > 1 else 0.0
        ),
    }
    return stats, pics_R, locs_R, senyal_filtrat
