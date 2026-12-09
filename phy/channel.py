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

# Importa annotations desde __future__.
from __future__ import annotations

# Importa math.
import math
# Importa Dict desde typing.
from typing import Dict

# Importa np.
import numpy as np

# Importa PerturbationConfig desde config.
from config import PerturbationConfig


class SimulatedChannel:
    """Canal en memoria que aplica perturbaciones físicas configurables al audio."""

    # Define «__init__», que agrupa este paso para reutilizarlo dentro del módulo.
    def __init__(self, sample_rate: int = 48000, seed: int | None = None) -> None:
        # Fija las muestras de audio por segundo.
        self.sample_rate = sample_rate
        # Fija el generador de perturbaciones de la prueba con el resultado de «default_rng».
        self.rng = np.random.default_rng(seed)
        # Fija «last_stats».
        self.last_stats: Dict[str, float] = {
            "snr_estimated_db": 60.0,
            "attenuation_measured_db": 0.0,
        }

    # Ejecuta la simulación del protocolo Python y prepara resultados para el panel anterior.
    def transmit(
        self,
        signal: np.ndarray,
        perturb: PerturbationConfig | None = None,
    ) -> np.ndarray:
        """
        Aplica las perturbaciones activas a `signal` y calcula métricas reales
        de SNR estimada y atenuación medida.
        """
        # Comprueba si len(signal) == 0.
        if len(signal) == 0:
            # Devuelve «copy» a quien invocó esta función.
            return signal.copy()

        # Fija «x» con el resultado de «copy».
        x = signal.astype(np.float64).copy()
        # Fija «input_rms».
        input_rms = float(np.sqrt(np.mean(x ** 2))) + 1e-12

        # Comprueba si perturb is None or not perturb.enabled.
        if perturb is None or not perturb.enabled:
            # Fija «last_stats».
            self.last_stats = {
                "snr_estimated_db": 60.0,
                "attenuation_measured_db": 0.0,
            }
            # Devuelve «astype» a quien invocó esta función.
            return x.astype(np.float32)

        # 1. Atenuación en dB: V_out = V_in * 10^(-A_dB / 20)
        if perturb.attenuation_db > 0.0:
            # Fija «gain».
            gain = 10.0 ** (-perturb.attenuation_db / 20.0)
            # Actualiza «x».
            x *= gain

        # 2. Eco / reflexión multicamino (paredes del aula)
        if perturb.echo_enabled and perturb.echo_delay_ms > 0.0:
            # Fija «delay_samples» con el resultado de «max».
            delay_samples = max(1, int(round(perturb.echo_delay_ms * self.sample_rate / 1000.0)))
            # Comprueba si delay_samples < len(x).
            if delay_samples < len(x):
                # Fija «echo» con el resultado de «zeros_like».
                echo = np.zeros_like(x)
                # Fija «echo».
                echo[delay_samples:] = x[:-delay_samples] * perturb.echo_gain
                # Fija «x».
                x = x + echo

        # 3. Desfase de reloj (clock drift en ppm)
        if abs(perturb.clock_drift_ppm) > 1e-3 and len(x) > 4:
            # Fija «factor».
            factor = 1.0 + (perturb.clock_drift_ppm * 1e-6)
            # Fija «old_idx» con el resultado de «arange».
            old_idx = np.arange(len(x), dtype=np.float64)
            # Fija «new_idx» con el resultado de «linspace».
            new_idx = np.linspace(0.0, (len(x) - 1) * factor, len(x))
            # Fija «new_idx» con el resultado de «clip».
            new_idx = np.clip(new_idx, 0.0, len(x) - 1)
            # Fija «x» con el resultado de «interp».
            x = np.interp(new_idx, old_idx, x)

        # 4. Distorsión por recorte / saturación (clipping)
        if perturb.clipping_threshold < 1.0:
            # Fija «thr» con el resultado de «max».
            thr = max(0.05, perturb.clipping_threshold)
            # Fija «x» con el resultado de «clip».
            x = np.clip(x, -thr, thr)

        # 5. Ruido gaussiano blanco aditivo (AWGN) según SNR deseada
        sig_power = float(np.mean(x ** 2)) + 1e-12
        # Fija «noise_power».
        noise_power = 0.0
        # Comprueba si perturb.gaussian_noise.
        if perturb.gaussian_noise:
            # Fija «snr_linear».
            snr_linear = 10.0 ** (perturb.snr_db / 10.0)
            # Fija «noise_power».
            noise_power = sig_power / max(snr_linear, 1e-9)
            # Fija las muestras de ruido con el resultado de «normal».
            noise = self.rng.normal(0.0, math.sqrt(noise_power), size=len(x))
            # Fija «x».
            x = x + noise

        # 6. Ruido impulsivo (clics / golpes ambientales)
        if perturb.impulsive_noise_prob > 0.0:
            # Fija «mask».
            mask = self.rng.random(len(x)) < perturb.impulsive_noise_prob
            # Fija «impulses».
            impulses = self.rng.choice([-1.0, 1.0], size=len(x)) * perturb.impulsive_noise_amp
            # Fija «x».
            x = x + np.where(mask, impulses, 0.0)

        # Fija «output_rms».
        output_rms = float(np.sqrt(np.mean(x ** 2))) + 1e-12
        # Fija «attenuation_measured» con el resultado de «max».
        attenuation_measured = max(0.0, 20.0 * math.log10(input_rms / output_rms))
        # Fija «snr_est».
        snr_est = (
            10.0 * math.log10(sig_power / noise_power)
            if noise_power > 0.0
            else 60.0
        )

        # Fija «last_stats».
        self.last_stats = {
            "snr_estimated_db": round(float(snr_est), 2),
            "attenuation_measured_db": round(float(attenuation_measured), 2),
        }
        # Devuelve «astype» a quien invocó esta función.
        return np.clip(x, -1.0, 1.0).astype(np.float32)
