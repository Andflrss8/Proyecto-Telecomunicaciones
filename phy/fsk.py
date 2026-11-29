"""
phy/fsk.py — Modulación y Demodulación FSK (Frequency Shift Keying).

Relación con Telecomunicaciones:
- Modulación FSK binaria (BFSK): representa el bit '0' con la frecuencia f0 y el bit '1'
  con la frecuencia f1.
- Modo serie vs. paralelo: en modo serie se transmite 1 bit por símbolo usando una
  pareja de frecuencias; en modo paralelo se transmiten 8 bits simultáneos sumando
  8 portadoras ortogonales (multi-tono), aumentando la tasa binaria a costa de
  mayor complejidad y menor energía por portadora.
- Algoritmo de Goertzel: calcula eficientemente la magnitud de la DFT en frecuencias
  específicas (O(N) por frecuencia) en lugar de calcular toda la FFT (O(N log N)).
  Es ideal para FSK porque solo necesitamos medir energía en f0 y f1 (o las 8 portadoras).
"""

from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

import numpy as np
from scipy.signal import lfilter


def goertzel_power(samples: np.ndarray, target_freq: float, sample_rate: int) -> float:
    """
    Calcula la potencia espectral en `target_freq` usando el algoritmo de Goertzel.

    ¿Por qué Goertzel?
    En lugar de computar todo el espectro con FFT, el filtro IIR de segundo orden de
    Goertzel evalúa un único bin (incluso frecuencias no enteras) en tiempo O(N),
    reduciendo latencia en demodulación en tiempo real.
    """
    n = len(samples)
    if n == 0:
        return 0.0

    # Ventana Hann para reducir fuga espectral (spectral leakage) entre f0 y f1
    window = np.hanning(n)
    x = samples.astype(np.float64) * window

    omega = 2.0 * math.pi * target_freq / float(sample_rate)
    coeff = 2.0 * math.cos(omega)

    # Filtro IIR de Goertzel ejecutado en C con scipy.signal.lfilter
    y = lfilter([1.0], [1.0, -coeff, 1.0], x)
    s_prev = float(y[-1])
    s_prev2 = float(y[-2]) if n >= 2 else 0.0

    # Magnitud al cuadrado normalizada por N^2
    power = s_prev2 * s_prev2 + s_prev * s_prev - coeff * s_prev * s_prev2
    return max(0.0, float(power) / (n * n))


def compute_fft(
    samples: np.ndarray, sample_rate: int
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Calcula el espectro de frecuencias (FFT unilateral) en dB para visualización.
    Retorna (frecuencias_hz, magnitudes_db).
    """
    n = len(samples)
    if n == 0:
        return np.array([], dtype=np.float64), np.array([], dtype=np.float64)

    window = np.hanning(n)
    spectrum = np.fft.rfft(samples.astype(np.float64) * window)
    freqs = np.fft.rfftfreq(n, d=1.0 / float(sample_rate))
    mag = np.abs(spectrum) / (np.sum(window) / 2.0 + 1e-12)
    mag_db = 20.0 * np.log10(np.maximum(mag, 1e-9))
    return freqs, mag_db


class FSKModulator:
    """Genera señales de audio FSK en modo serie o paralelo."""

    def __init__(
        self,
        sample_rate: int = 48000,
        baud_rate: float = 50.0,
        freq_0: float = 18500.0,
        freq_1: float = 19500.0,
        amplitude: float = 0.6,
        parallel_freqs: Sequence[float] | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.baud_rate = baud_rate
        self.freq_0 = freq_0
        self.freq_1 = freq_1
        self.amplitude = amplitude
        self.parallel_freqs = list(parallel_freqs) if parallel_freqs else []
        self.samples_per_symbol = max(8, int(round(sample_rate / baud_rate)))

    def _envelope(self, n: int) -> np.ndarray:
        """
        Envolvente suavizada (Tukey / coseno alzado en los bordes) para evitar
        discontinuidades abruptas que generan clics audibles y ensanchamiento espectral.
        """
        env = np.ones(n, dtype=np.float64)
        ramp = max(2, min(n // 8, int(0.002 * self.sample_rate)))
        if ramp * 2 < n:
            t = np.linspace(0.0, math.pi, ramp)
            fade_in = 0.5 * (1.0 - np.cos(t))
            env[:ramp] = fade_in
            env[-ramp:] = fade_in[::-1]
        return env

    def modulate_serial(
        self,
        bits: Sequence[int],
        freq_0: float | None = None,
        freq_1: float | None = None,
    ) -> np.ndarray:
        """Modula una secuencia de bits en FSK serie (1 bit por símbolo)."""
        if not bits:
            return np.zeros(0, dtype=np.float32)

        f0 = self.freq_0 if freq_0 is None else freq_0
        f1 = self.freq_1 if freq_1 is None else freq_1
        sps = self.samples_per_symbol
        t = np.arange(sps, dtype=np.float64) / float(self.sample_rate)
        env = self._envelope(sps)

        # Precalculamos las formas de onda de 0 y 1 para eficiencia
        tone_0 = (self.amplitude * env * np.sin(2.0 * math.pi * f0 * t)).astype(
            np.float32
        )
        tone_1 = (self.amplitude * env * np.sin(2.0 * math.pi * f1 * t)).astype(
            np.float32
        )

        chunks = [tone_1 if int(b) else tone_0 for b in bits]
        return np.concatenate(chunks)

    def modulate_parallel(self, bits: Sequence[int]) -> np.ndarray:
        """
        Modula bits en modo paralelo: agrupa de 8 en 8 bits y transmite los 8 bits
        simultáneamente usando 8 portadoras distintas (1 símbolo = 1 byte).
        """
        if not bits:
            return np.zeros(0, dtype=np.float32)
        if len(self.parallel_freqs) != 8:
            raise ValueError("El modo paralelo requiere exactamente 8 frecuencias.")

        # Rellenar con ceros si la longitud no es múltiplo de 8
        padded = list(bits)
        rem = len(padded) % 8
        if rem != 0:
            padded.extend([0] * (8 - rem))

        sps = self.samples_per_symbol
        t = np.arange(sps, dtype=np.float64) / float(self.sample_rate)
        env = self._envelope(sps)
        carriers = [np.sin(2.0 * math.pi * f * t) for f in self.parallel_freqs]

        # Normalizamos por el número de portadoras activas (hasta 8) para evitar recorte
        per_tone_amp = self.amplitude / 8.0
        symbols: List[np.ndarray] = []

        for i in range(0, len(padded), 8):
            byte_bits = padded[i : i + 8]
            sig = np.zeros(sps, dtype=np.float64)
            # Portadora de referencia piloto siempre activa? Usamos umbral relativo a potencia total
            for bit_val, carrier in zip(byte_bits, carriers):
                if int(bit_val):
                    sig += carrier
            sig = per_tone_amp * env * sig
            symbols.append(sig.astype(np.float32))

        return np.concatenate(symbols)


class FSKDemodulator:
    """Demodula señales FSK serie o paralelo mediante Goertzel."""

    def __init__(
        self,
        sample_rate: int = 48000,
        baud_rate: float = 50.0,
        freq_0: float = 18500.0,
        freq_1: float = 19500.0,
        parallel_freqs: Sequence[float] | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.baud_rate = baud_rate
        self.freq_0 = freq_0
        self.freq_1 = freq_1
        self.parallel_freqs = list(parallel_freqs) if parallel_freqs else []
        self.samples_per_symbol = max(8, int(round(sample_rate / baud_rate)))

    def demodulate_serial(
        self,
        samples: np.ndarray,
        num_bits: int | None = None,
        freq_0: float | None = None,
        freq_1: float | None = None,
    ) -> Tuple[List[int], Dict[str, float]]:
        """
        Demodula una señal FSK serie comparando la energía de Goertzel en f0 y f1
        para cada ventana de símbolo.
        """
        f0 = self.freq_0 if freq_0 is None else freq_0
        f1 = self.freq_1 if freq_1 is None else freq_1
        sps = self.samples_per_symbol

        total_symbols = len(samples) // sps
        if num_bits is not None:
            total_symbols = min(total_symbols, num_bits)

        bits: List[int] = []
        sig_energies: List[float] = []
        noise_margins: List[float] = []

        for idx in range(total_symbols):
            chunk = samples[idx * sps : (idx + 1) * sps]
            p0 = goertzel_power(chunk, f0, self.sample_rate)
            p1 = goertzel_power(chunk, f1, self.sample_rate)
            bits.append(1 if p1 > p0 else 0)
            sig_energies.append(max(p0, p1))
            noise_margins.append(abs(p1 - p0) / (p0 + p1 + 1e-12))

        avg_conf = float(np.mean(noise_margins)) if noise_margins else 0.0
        avg_power = float(np.mean(sig_energies)) if sig_energies else 0.0
        return bits, {"confidence": avg_conf, "avg_symbol_power": avg_power}

    def demodulate_parallel(
        self,
        samples: np.ndarray,
        num_bytes: int | None = None,
    ) -> Tuple[List[int], Dict[str, float]]:
        """
        Demodula señal FSK paralelo (8 tonos simultáneos por símbolo).
        Evalúa la energía de Goertzel en cada una de las 8 portadoras respecto al
        umbral adaptativo basado en la energía de la banda.
        """
        if len(self.parallel_freqs) != 8:
            raise ValueError("El modo paralelo requiere exactamente 8 frecuencias.")

        sps = self.samples_per_symbol
        total_symbols = len(samples) // sps
        if num_bytes is not None:
            total_symbols = min(total_symbols, num_bytes)

        bits: List[int] = []
        powers_all: List[float] = []

        for idx in range(total_symbols):
            chunk = samples[idx * sps : (idx + 1) * sps]
            # Potencia total en el símbolo (Parseval) para umbral adaptativo
            total_pow = float(np.mean(chunk.astype(np.float64) ** 2)) + 1e-12
            tone_powers = [
                goertzel_power(chunk, f, self.sample_rate) for f in self.parallel_freqs
            ]
            # En ventana Hann, un tono puro aporta ~0.25 * (A^2/2) en Goertzel normalizado.
            # Comparamos contra un umbral relativo respecto al máximo posible o energía media.
            # Si hay 8 portadoras, la referencia de ruido fuera de banda se estima con una
            # frecuencia intermedia o con un umbral mínimo de energía del símbolo.
            ref_floor = max(1e-7, total_pow * 0.015)
            for tp in tone_powers:
                bits.append(1 if tp > ref_floor else 0)
                powers_all.append(tp)

        avg_power = float(np.mean(powers_all)) if powers_all else 0.0
        return bits, {"confidence": 1.0 if avg_power > 1e-6 else 0.0, "avg_symbol_power": avg_power}
