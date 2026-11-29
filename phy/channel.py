"""
phy/channel.py — Canal Simulado y Perturbaciones del Medio.

Relación con Telecomunicaciones:
Modela el aire como medio de transmisión no guiado sujeto a perturbaciones:
- Ruido gaussiano (AWGN) con SNR ajustable en dB.
- Ruido impulsivo (picos breves de interferencia ambiental).
- Atenuación por distancia en dB: G = 10^(-atenuacion_dB / 20).
- Distorsión no lineal por recorte/saturación (clipping).
- Eco / reflexión multicamino (señal retardada sumada a la directa).
- Desfase de reloj (clock drift en ppm mediante remuestreo lineal).
"""

from __future__ import annotations

import math
from typing import Dict

import numpy as np

from config import PerturbationConfig


class SimulatedChannel:
    """Canal en memoria que aplica perturbaciones físicas configurables al audio."""

    def __init__(self, sample_rate: int = 48000, seed: int | None = None) -> None:
        self.sample_rate = sample_rate
        self.rng = np.random.default_rng(seed)
        self.last_stats: Dict[str, float] = {
            "snr_estimated_db": 60.0,
            "attenuation_measured_db": 0.0,
        }

    def transmit(
        self,
        signal: np.ndarray,
        perturb: PerturbationConfig | None = None,
    ) -> np.ndarray:
        """
        Aplica las perturbaciones activas a `signal` y calcula métricas reales
        de SNR estimada y atenuación medida.
        """
        if len(signal) == 0:
            return signal.copy()

        x = signal.astype(np.float64).copy()
        input_rms = float(np.sqrt(np.mean(x ** 2))) + 1e-12

        if perturb is None or not perturb.enabled:
            self.last_stats = {
                "snr_estimated_db": 60.0,
                "attenuation_measured_db": 0.0,
            }
            return x.astype(np.float32)

        # 1. Atenuación en dB: V_out = V_in * 10^(-A_dB / 20)
        if perturb.attenuation_db > 0.0:
            gain = 10.0 ** (-perturb.attenuation_db / 20.0)
            x *= gain

        # 2. Eco / reflexión multicamino (paredes del aula)
        if perturb.echo_enabled and perturb.echo_delay_ms > 0.0:
            delay_samples = max(1, int(round(perturb.echo_delay_ms * self.sample_rate / 1000.0)))
            if delay_samples < len(x):
                echo = np.zeros_like(x)
                echo[delay_samples:] = x[:-delay_samples] * perturb.echo_gain
                x = x + echo

        # 3. Desfase de reloj (clock drift en ppm)
        if abs(perturb.clock_drift_ppm) > 1e-3 and len(x) > 4:
            factor = 1.0 + (perturb.clock_drift_ppm * 1e-6)
            old_idx = np.arange(len(x), dtype=np.float64)
            new_idx = np.linspace(0.0, (len(x) - 1) * factor, len(x))
            new_idx = np.clip(new_idx, 0.0, len(x) - 1)
            x = np.interp(new_idx, old_idx, x)

        # 4. Distorsión por recorte / saturación (clipping)
        if perturb.clipping_threshold < 1.0:
            thr = max(0.05, perturb.clipping_threshold)
            x = np.clip(x, -thr, thr)

        # 5. Ruido gaussiano blanco aditivo (AWGN) según SNR deseada
        sig_power = float(np.mean(x ** 2)) + 1e-12
        noise_power = 0.0
        if perturb.gaussian_noise:
            snr_linear = 10.0 ** (perturb.snr_db / 10.0)
            noise_power = sig_power / max(snr_linear, 1e-9)
            noise = self.rng.normal(0.0, math.sqrt(noise_power), size=len(x))
            x = x + noise

        # 6. Ruido impulsivo (clics / golpes ambientales)
        if perturb.impulsive_noise_prob > 0.0:
            mask = self.rng.random(len(x)) < perturb.impulsive_noise_prob
            impulses = self.rng.choice([-1.0, 1.0], size=len(x)) * perturb.impulsive_noise_amp
            x = x + np.where(mask, impulses, 0.0)

        output_rms = float(np.sqrt(np.mean(x ** 2))) + 1e-12
        attenuation_measured = max(0.0, 20.0 * math.log10(input_rms / output_rms))
        snr_est = (
            10.0 * math.log10(sig_power / noise_power)
            if noise_power > 0.0
            else 60.0
        )

        self.last_stats = {
            "snr_estimated_db": round(float(snr_est), 2),
            "attenuation_measured_db": round(float(attenuation_measured), 2),
        }
        return np.clip(x, -1.0, 1.0).astype(np.float32)
