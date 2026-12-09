"""
phy/calibration.py — Calibración de Banda Frecuencia y Curvas Comparativas BER vs. SNR.

Relación con Telecomunicaciones:
Muchos micrófonos y bocinas de celular atenúan fuertemente por encima de 19-20 kHz.
El modo de calibración barre un conjunto de frecuencias, mide la respuesta recibida
con Goertzel y sugiere la mejor banda operativa (ultrasónica o audible de respaldo).
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa math.
import math
# Importa Dict, List, Tuple desde typing.
from typing import Dict, List, Tuple

# Importa np.
import numpy as np

# Importa PerturbationConfig, TelecomConfig desde config.
from config import PerturbationConfig, TelecomConfig
# Importa ARQSession desde link.arq.
from link.arq import ARQSession
# Importa goertzel_power desde phy.fsk.
from phy.fsk import goertzel_power


def generate_calibration_sweep(
    sample_rate: int = 48000,
    freqs: List[float] | None = None,
    tone_duration_s: float = 0.08,
    amplitude: float = 0.5,
) -> Tuple[np.ndarray, List[float], int]:
    """
    Genera una secuencia de tonos puros para calibrar el par bocina-micrófono.
    Retorna (audio_float32, lista_frecuencias, muestras_por_tono).
    """
    # Comprueba si freqs is None.
    if freqs is None:
        # Fija las frecuencias de análisis.
        freqs = [
            1200.0, 2200.0, 3200.0, 8000.0, 12000.0,
            16000.0, 17000.0, 17500.0, 18000.0, 18500.0,
            19000.0, 19500.0, 20000.0, 20500.0,
        ]
    # Fija «nyquist».
    nyquist = sample_rate / 2.0
    # Fija «valid_freqs».
    valid_freqs = [f for f in freqs if 100.0 < f < nyquist - 100.0]
    # Fija «n_tone» con el resultado de «max».
    n_tone = max(64, int(round(sample_rate * tone_duration_s)))
    # Fija «t».
    t = np.arange(n_tone, dtype=np.float64) / float(sample_rate)

    # Prepara «chunks» como colección vacía para acumular resultados.
    chunks: List[np.ndarray] = []
    # Procesa cada «f» de «valid_freqs».
    for f in valid_freqs:
        # Fija «tone».
        tone = amplitude * np.sin(2.0 * math.pi * f * t)
        # Incorpora el resultado a «chunks».
        chunks.append(tone.astype(np.float32))

    # Devuelve «valid_freqs, n_tone» a quien invocó esta función.
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32), valid_freqs, n_tone


def analyze_calibration_response(
    recorded: np.ndarray,
    freqs: List[float],
    n_tone: int,
    sample_rate: int = 48000,
) -> Dict[str, object]:
    """
    Mide la respuesta en frecuencia de `recorded` y sugiere la mejor pareja
    (freq_0, freq_1) en banda ultrasónica o audible si el hardware atenúa >18 kHz.
    """
    # Prepara «responses» como colección vacía para acumular resultados.
    responses: List[Dict[str, float]] = []
    # Procesa cada «idx, f» de «enumerate».
    for idx, f in enumerate(freqs):
        # Fija «start».
        start = idx * n_tone
        # Fija «end».
        end = start + n_tone
        # Comprueba si end > len(recorded).
        if end > len(recorded):
            # Termina el recorrido en este punto.
            break
        # Fija «seg» con la parte indicada de «recorded».
        seg = recorded[start:end]
        # Fija «p» con el resultado de «goertzel_power».
        p = goertzel_power(seg, f, sample_rate)
        # Fija «db».
        db = 10.0 * math.log10(max(p, 1e-12))
        # Incorpora el resultado a «responses».
        responses.append({"freq_hz": float(f), "power": float(p), "response_db": round(db, 2)})

    # Comprueba si not responses.
    if not responses:
        # Devuelve el valor calculado a quien invocó esta función.
        return {
            "responses": [],
            "recommended_band": "audible",
            "suggested_freq_0": 1200.0,
            "suggested_freq_1": 2200.0,
            "note": "No se capturó audio suficiente para calibrar.",
        }

    # Fija «ultra».
    ultra = [r for r in responses if r["freq_hz"] >= 17500.0]
    # Fija «ultra_sorted» con el resultado de «sorted».
    ultra_sorted = sorted(ultra, key=lambda r: r["response_db"], reverse=True)
    # Fija «max_all» con el resultado de «max».
    max_all = max(r["response_db"] for r in responses)

    # Si las dos mejores frecuencias ultrasónicas están dentro de -18 dB del pico global, son viables
    if len(ultra_sorted) >= 2 and ultra_sorted[1]["response_db"] > max_all - 18.0 and ultra_sorted[1]["response_db"] > -55.0:
        # Fija «f_pair» con el resultado de «sorted».
        f_pair = sorted([ultra_sorted[0]["freq_hz"], ultra_sorted[1]["freq_hz"]])
        # Devuelve el valor calculado a quien invocó esta función.
        return {
            "responses": responses,
            "recommended_band": "ultrasonido",
            "suggested_freq_0": f_pair[0],
            "suggested_freq_1": f_pair[1],
            "note": f"Banda ultrasónica viable ({f_pair[0]:.0f} Hz / {f_pair[1]:.0f} Hz).",
        }

    # Fija «audible».
    audible = [r for r in responses if 800.0 <= r["freq_hz"] <= 4000.0]
    # Fija «aud_sorted» con el resultado de «sorted».
    aud_sorted = sorted(audible, key=lambda r: r["response_db"], reverse=True)
    # Comprueba si len(aud_sorted) >= 2.
    if len(aud_sorted) >= 2:
        # Fija «f_pair» con el resultado de «sorted».
        f_pair = sorted([aud_sorted[0]["freq_hz"], aud_sorted[1]["freq_hz"]])
    else:
        # Fija «f_pair».
        f_pair = [1200.0, 2200.0]

    # Devuelve el valor calculado a quien invocó esta función.
    return {
        "responses": responses,
        "recommended_band": "audible",
        "suggested_freq_0": f_pair[0],
        "suggested_freq_1": f_pair[1],
        "note": (
            "El hardware atenúa fuertemente >17.5 kHz; se recomienda usar el modo "
            f"audible de respaldo ({f_pair[0]:.0f} Hz / {f_pair[1]:.0f} Hz)."
        ),
    }


def run_ber_vs_snr_sweep(
    snr_values: List[float] | None = None,
) -> Dict[str, object]:
    """
    Genera datos comparativos de BER y Throughput efectivo vs. SNR (dB) para
    distintos métodos de control de errores (Sin corrección, Hamming 8,4, CRC16+ARQ).
    """
    # Comprueba si snr_values is None.
    if snr_values is None:
        # Fija «snr_values».
        snr_values = [0.0, 5.0, 10.0, 15.0, 20.0, 25.0]

    # Fija «profiles».
    profiles = [
        ("Sin corrección (Simplex)", "simplex", "ninguna", "ninguna"),
        ("Hamming (8,4)", "simplex", "crc8", "hamming84"),
        ("CRC-16 + Stop-and-Wait", "half_duplex", "crc16", "stop_and_wait"),
    ]

    # Prepara «series» como colección vacía para acumular resultados.
    series: Dict[str, List[Dict[str, float]]] = {}
    # Procesa cada «label, direction, det, corr» de «profiles».
    for label, direction, det, corr in profiles:
        # Prepara «points» como colección vacía para acumular resultados.
        points: List[Dict[str, float]] = []
        # Procesa cada «snr» de «snr_values».
        for snr in snr_values:
            # Fija la configuración del enlace con el resultado de «TelecomConfig».
            cfg = TelecomConfig(
                # Pasa el parámetro «transmission_direction» a esta operación.
                transmission_direction=direction,
                # Pasa el parámetro «error_detection» a esta operación.
                error_detection=det,
                # Pasa el parámetro «error_correction» a esta operación.
                error_correction=corr,
                # Pasa el parámetro «baud_rate» a esta operación.
                baud_rate=200.0,
                # Pasa el parámetro «frame_payload_size» a esta operación.
                frame_payload_size=8,
                # Pasa el parámetro «max_retries» a esta operación.
                max_retries=3,
                # Pasa el parámetro «perturbations» a esta operación.
                perturbations=PerturbationConfig(
                    # Pasa el parámetro «enabled» a esta operación.
                    enabled=True, gaussian_noise=True, snr_db=snr
                ),
            )
            # Ejecuta «apply_band_preset» en esta etapa.
            cfg.apply_band_preset(audible=True)
            # Fija el informe de la simulación con el resultado de «run_simulated».
            res = ARQSession(cfg, rng_seed=100 + int(snr)).run_simulated("Telecom SNR")
            # Incorpora el resultado a «points».
            points.append(
                {
                    "snr_db": snr,
                    "ber": res.metrics.get("ber", 1.0),
                    "effective_bps": res.metrics.get("effective_bps", 0.0),
                }
            )
        # Fija «series».
        series[label] = points

    # Devuelve el valor calculado a quien invocó esta función.
    return {"snr_values": snr_values, "series": series}
