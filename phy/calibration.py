"""
phy/calibration.py — Calibración de Banda Frecuencia y Curvas Comparativas BER vs. SNR.

Relación con Telecomunicaciones:
Muchos micrófonos y bocinas de celular atenúan fuertemente por encima de 19-20 kHz.
El modo de calibración barre un conjunto de frecuencias, mide la respuesta recibida
con Goertzel y sugiere la mejor banda operativa (ultrasónica o audible de respaldo).
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np

from config import PerturbationConfig, TelecomConfig
from link.arq import ARQSession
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
    if freqs is None:
        freqs = [
            1200.0, 2200.0, 3200.0, 8000.0, 12000.0,
            16000.0, 17000.0, 17500.0, 18000.0, 18500.0,
            19000.0, 19500.0, 20000.0, 20500.0,
        ]
    nyquist = sample_rate / 2.0
    valid_freqs = [f for f in freqs if 100.0 < f < nyquist - 100.0]
    n_tone = max(64, int(round(sample_rate * tone_duration_s)))
    t = np.arange(n_tone, dtype=np.float64) / float(sample_rate)

    chunks: List[np.ndarray] = []
    for f in valid_freqs:
        tone = amplitude * np.sin(2.0 * math.pi * f * t)
        chunks.append(tone.astype(np.float32))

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
    responses: List[Dict[str, float]] = []
    for idx, f in enumerate(freqs):
        start = idx * n_tone
        end = start + n_tone
        if end > len(recorded):
            break
        seg = recorded[start:end]
        p = goertzel_power(seg, f, sample_rate)
        db = 10.0 * math.log10(max(p, 1e-12))
        responses.append({"freq_hz": float(f), "power": float(p), "response_db": round(db, 2)})

    if not responses:
        return {
            "responses": [],
            "recommended_band": "audible",
            "suggested_freq_0": 1200.0,
            "suggested_freq_1": 2200.0,
            "note": "No se capturó audio suficiente para calibrar.",
        }

    ultra = [r for r in responses if r["freq_hz"] >= 17500.0]
    ultra_sorted = sorted(ultra, key=lambda r: r["response_db"], reverse=True)
    max_all = max(r["response_db"] for r in responses)

    # Si las dos mejores frecuencias ultrasónicas están dentro de -18 dB del pico global, son viables
    if len(ultra_sorted) >= 2 and ultra_sorted[1]["response_db"] > max_all - 18.0 and ultra_sorted[1]["response_db"] > -55.0:
        f_pair = sorted([ultra_sorted[0]["freq_hz"], ultra_sorted[1]["freq_hz"]])
        return {
            "responses": responses,
            "recommended_band": "ultrasonido",
            "suggested_freq_0": f_pair[0],
            "suggested_freq_1": f_pair[1],
            "note": f"Banda ultrasónica viable ({f_pair[0]:.0f} Hz / {f_pair[1]:.0f} Hz).",
        }

    audible = [r for r in responses if 800.0 <= r["freq_hz"] <= 4000.0]
    aud_sorted = sorted(audible, key=lambda r: r["response_db"], reverse=True)
    if len(aud_sorted) >= 2:
        f_pair = sorted([aud_sorted[0]["freq_hz"], aud_sorted[1]["freq_hz"]])
    else:
        f_pair = [1200.0, 2200.0]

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
    if snr_values is None:
        snr_values = [0.0, 5.0, 10.0, 15.0, 20.0, 25.0]

    profiles = [
        ("Sin corrección (Simplex)", "simplex", "ninguna", "ninguna"),
        ("Hamming (8,4)", "simplex", "crc8", "hamming84"),
        ("CRC-16 + Stop-and-Wait", "half_duplex", "crc16", "stop_and_wait"),
    ]

    series: Dict[str, List[Dict[str, float]]] = {}
    for label, direction, det, corr in profiles:
        points: List[Dict[str, float]] = []
        for snr in snr_values:
            cfg = TelecomConfig(
                transmission_direction=direction,
                error_detection=det,
                error_correction=corr,
                baud_rate=200.0,
                frame_payload_size=8,
                max_retries=3,
                perturbations=PerturbationConfig(
                    enabled=True, gaussian_noise=True, snr_db=snr
                ),
            )
            cfg.apply_band_preset(audible=True)
            res = ARQSession(cfg, rng_seed=100 + int(snr)).run_simulated("Telecom SNR")
            points.append(
                {
                    "snr_db": snr,
                    "ber": res.metrics.get("ber", 1.0),
                    "effective_bps": res.metrics.get("effective_bps", 0.0),
                }
            )
        series[label] = points

    return {"snr_values": snr_values, "series": series}
