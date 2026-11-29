"""
phy/sync.py — Sincronización de bits: Asíncrona, Síncrona e Isócrona.

Relación con Telecomunicaciones:
- Transmisión Asíncrona: cada byte se delimita con 1 bit de inicio (0) y 1 bit de
  parada (1), permitiendo que el receptor se resincronice carácter por carácter.
- Transmisión Síncrona: se envía un bloque completo precedido por un preámbulo de
  entrenamiento (patrón alternante 1010... + palabra de sincronización) para
  recuperar la fase del reloj de símbolo.
- Transmisión Isócrona: los bytes se transmiten a intervalos de tiempo fijos y
  constantes (con ranuras de guarda deterministas entre caracteres).
"""

from __future__ import annotations

from typing import List, Sequence, Tuple

import numpy as np

from config import SyncType
from phy.fsk import goertzel_power

# Preámbulo estándar de 16 bits: entrenamiento de reloj (10101010) + SFD (11001100)
DEFAULT_PREAMBLE_BITS: List[int] = [
    1, 0, 1, 0, 1, 0, 1, 0,
    1, 1, 0, 0, 1, 1, 0, 0,
]


def bytes_to_bits(data: bytes) -> List[int]:
    """Convierte una secuencia de bytes a lista de bits (MSB primero)."""
    bits: List[int] = []
    for byte in data:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)
    return bits


def bits_to_bytes(bits: Sequence[int]) -> bytes:
    """Convierte una lista de bits (MSB primero) a bytes."""
    usable = len(bits) - (len(bits) % 8)
    out = bytearray()
    for i in range(0, usable, 8):
        val = 0
        for b in bits[i : i + 8]:
            val = (val << 1) | (1 if b else 0)
        out.append(val)
    return bytes(out)


def encode_sync_bits(
    frame_bytes: bytes,
    sync_mode: SyncType,
    isochronous_gap_symbols: int = 1,
) -> List[int]:
    """
    Aplica el esquema de sincronización seleccionado a los bytes de una trama.
    - asincrona: [preámbulo corto] + por cada byte: [start=0] + 8 bits + [stop=1]
    - sincrona: [preámbulo 16 bits] + flujo continuo de bits
    - isocrona: [preámbulo 16 bits] + por cada byte: 8 bits + N bits de guarda (1)
    """
    if sync_mode == "asincrona":
        out: List[int] = list(DEFAULT_PREAMBLE_BITS)
        for byte in frame_bytes:
            out.append(0)  # Bit de inicio (Start bit)
            for shift in range(7, -1, -1):
                out.append((byte >> shift) & 1)
            out.append(1)  # Bit de parada (Stop bit)
        return out

    if sync_mode == "isocrona":
        out = list(DEFAULT_PREAMBLE_BITS)
        gap = [1] * max(1, isochronous_gap_symbols)
        for byte in frame_bytes:
            for shift in range(7, -1, -1):
                out.append((byte >> shift) & 1)
            out.extend(gap)
        return out

    # Modo síncrono: preámbulo + flujo continuo
    return list(DEFAULT_PREAMBLE_BITS) + bytes_to_bits(frame_bytes)


def decode_sync_bits(
    bits: Sequence[int],
    sync_mode: SyncType,
    isochronous_gap_symbols: int = 1,
) -> Tuple[bytes, int]:
    """
    Extrae los bytes útiles a partir de los bits demodulados (sin el preámbulo),
    validando los bits de sincronización según el modo.
    Retorna (bytes_decodificados, errores_de_framing_detectados).
    """
    framing_errors = 0

    if sync_mode == "asincrona":
        out = bytearray()
        i = 0
        while i + 10 <= len(bits):
            start_bit = bits[i]
            data_bits = bits[i + 1 : i + 9]
            stop_bit = bits[i + 9]
            if start_bit != 0 or stop_bit != 1:
                framing_errors += 1
            val = 0
            for b in data_bits:
                val = (val << 1) | (1 if b else 0)
            out.append(val)
            i += 10
        return bytes(out), framing_errors

    if sync_mode == "isocrona":
        step = 8 + max(1, isochronous_gap_symbols)
        out = bytearray()
        i = 0
        while i + step <= len(bits):
            data_bits = bits[i : i + 8]
            guard_bits = bits[i + 8 : i + step]
            if any(g != 1 for g in guard_bits):
                framing_errors += 1
            val = 0
            for b in data_bits:
                val = (val << 1) | (1 if b else 0)
            out.append(val)
            i += step
        return bytes(out), framing_errors

    # Modo síncrono
    return bits_to_bytes(bits), 0


def find_preamble_offset(
    samples: np.ndarray,
    sample_rate: int,
    baud_rate: float,
    freq_0: float,
    freq_1: float,
    preamble_bits: Sequence[int] = DEFAULT_PREAMBLE_BITS,
    step_divisor: int = 4,
) -> Tuple[int, float]:
    """
    Busca el inicio exacto del preámbulo en un buffer de audio continuo usando
    correlación de energía FSK deslizante.

    Retorna (sample_offset_fin_preambulo, score_normalizado [0..1]).
    Si no detecta un preámbulo válido, retorna (-1, 0.0).
    """
    sps = max(8, int(round(sample_rate / baud_rate)))
    n_pre = len(preamble_bits)
    total_pre_samples = n_pre * sps
    if len(samples) < total_pre_samples:
        return -1, 0.0

    step = max(1, sps // step_divisor)
    best_score = -1.0
    best_offset = -1

    # Energía mínima para descartar silencio absoluto
    rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))
    if rms < 1e-4:
        return -1, 0.0

    for start in range(0, len(samples) - total_pre_samples + 1, step):
        matched = 0.0
        energy_ok = 0
        for b_idx, expected in enumerate(preamble_bits):
            seg = samples[start + b_idx * sps : start + (b_idx + 1) * sps]
            p0 = goertzel_power(seg, freq_0, sample_rate)
            p1 = goertzel_power(seg, freq_1, sample_rate)
            total = p0 + p1 + 1e-12
            if total > 1e-7:
                energy_ok += 1
            detected = 1 if p1 > p0 else 0
            if detected == expected:
                matched += abs(p1 - p0) / total
        score = matched / n_pre if energy_ok >= n_pre // 2 else 0.0
        if score > best_score:
            best_score = score
            best_offset = start + total_pre_samples

    if best_score < 0.45:
        return -1, best_score
    return best_offset, best_score
