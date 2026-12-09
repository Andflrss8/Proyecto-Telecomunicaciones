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

# Importa annotations desde __future__.
from __future__ import annotations

# Importa List, Sequence, Tuple desde typing.
from typing import List, Sequence, Tuple

# Importa np.
import numpy as np

# Importa SyncType desde config.
from config import SyncType
# Importa goertzel_power desde phy.fsk.
from phy.fsk import goertzel_power

# Preámbulo estándar de 16 bits: entrenamiento de reloj (10101010) + SFD (11001100)
DEFAULT_PREAMBLE_BITS: List[int] = [
    1, 0, 1, 0, 1, 0, 1, 0,
    1, 1, 0, 0, 1, 1, 0, 0,
]


def bytes_to_bits(data: bytes) -> List[int]:
    """Convierte una secuencia de bytes a lista de bits (MSB primero)."""
    # Prepara la secuencia de ceros y unos como colección vacía para acumular resultados.
    bits: List[int] = []
    # Procesa cada «byte» de los datos del paso actual.
    for byte in data:
        # Procesa cada «shift» de «range».
        for shift in range(7, -1, -1):
            # Incorpora el resultado a la secuencia de ceros y unos.
            bits.append((byte >> shift) & 1)
    # Devuelve la secuencia de ceros y unos a quien invocó esta función.
    return bits


def bits_to_bytes(bits: Sequence[int]) -> bytes:
    """Convierte una lista de bits (MSB primero) a bytes."""
    # Fija «usable».
    usable = len(bits) - (len(bits) % 8)
    # Fija la salida acumulada con el resultado de «bytearray».
    out = bytearray()
    # Procesa cada «i» de «range».
    for i in range(0, usable, 8):
        # Fija «val».
        val = 0
        # Procesa cada «b» de la secuencia de ceros y unos.
        for b in bits[i : i + 8]:
            # Fija «val».
            val = (val << 1) | (1 if b else 0)
        # Incorpora el resultado a la salida acumulada.
        out.append(val)
    # Devuelve «bytes» a quien invocó esta función.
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
    # Comprueba si sync_mode == 'asincrona'.
    if sync_mode == "asincrona":
        # Fija la salida acumulada con el resultado de «list».
        out: List[int] = list(DEFAULT_PREAMBLE_BITS)
        # Procesa cada «byte» de «frame_bytes».
        for byte in frame_bytes:
            # Incorpora el resultado a la salida acumulada.
            out.append(0)  # Bit de inicio (Start bit)
            for shift in range(7, -1, -1):
                # Incorpora el resultado a la salida acumulada.
                out.append((byte >> shift) & 1)
            # Incorpora el resultado a la salida acumulada.
            out.append(1)  # Bit de parada (Stop bit)
        return out

    # Comprueba si sync_mode == 'isocrona'.
    if sync_mode == "isocrona":
        # Fija la salida acumulada con el resultado de «list».
        out = list(DEFAULT_PREAMBLE_BITS)
        # Fija «gap».
        gap = [1] * max(1, isochronous_gap_symbols)
        # Procesa cada «byte» de «frame_bytes».
        for byte in frame_bytes:
            # Procesa cada «shift» de «range».
            for shift in range(7, -1, -1):
                # Incorpora el resultado a la salida acumulada.
                out.append((byte >> shift) & 1)
            # Incorpora el resultado a la salida acumulada.
            out.extend(gap)
        # Devuelve la salida acumulada a quien invocó esta función.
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
    # Fija «framing_errors».
    framing_errors = 0

    # Comprueba si sync_mode == 'asincrona'.
    if sync_mode == "asincrona":
        # Fija la salida acumulada con el resultado de «bytearray».
        out = bytearray()
        # Fija «i».
        i = 0
        # Repite el bloque mientras i + 10 <= len(bits).
        while i + 10 <= len(bits):
            # Fija «start_bit» con la parte indicada de la secuencia de ceros y unos.
            start_bit = bits[i]
            # Fija «data_bits» con la parte indicada de la secuencia de ceros y unos.
            data_bits = bits[i + 1 : i + 9]
            # Fija «stop_bit» con la parte indicada de la secuencia de ceros y unos.
            stop_bit = bits[i + 9]
            # Comprueba si start_bit != 0 or stop_bit != 1.
            if start_bit != 0 or stop_bit != 1:
                # Actualiza «framing_errors».
                framing_errors += 1
            # Fija «val».
            val = 0
            # Procesa cada «b» de «data_bits».
            for b in data_bits:
                # Fija «val».
                val = (val << 1) | (1 if b else 0)
            # Incorpora el resultado a la salida acumulada.
            out.append(val)
            # Actualiza «i».
            i += 10
        # Devuelve «bytes, framing_errors» a quien invocó esta función.
        return bytes(out), framing_errors

    # Comprueba si sync_mode == 'isocrona'.
    if sync_mode == "isocrona":
        # Fija «step».
        step = 8 + max(1, isochronous_gap_symbols)
        # Fija la salida acumulada con el resultado de «bytearray».
        out = bytearray()
        # Fija «i».
        i = 0
        # Repite el bloque mientras i + step <= len(bits).
        while i + step <= len(bits):
            # Fija «data_bits» con la parte indicada de la secuencia de ceros y unos.
            data_bits = bits[i : i + 8]
            # Fija «guard_bits» con la parte indicada de la secuencia de ceros y unos.
            guard_bits = bits[i + 8 : i + step]
            # Comprueba si any((g != 1 for g in guard_bits)).
            if any(g != 1 for g in guard_bits):
                # Actualiza «framing_errors».
                framing_errors += 1
            # Fija «val».
            val = 0
            # Procesa cada «b» de «data_bits».
            for b in data_bits:
                # Fija «val».
                val = (val << 1) | (1 if b else 0)
            # Incorpora el resultado a la salida acumulada.
            out.append(val)
            # Actualiza «i».
            i += step
        # Devuelve «bytes, framing_errors» a quien invocó esta función.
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
    # Fija «sps» con el resultado de «max».
    sps = max(8, int(round(sample_rate / baud_rate)))
    # Fija «n_pre» con el resultado de «len».
    n_pre = len(preamble_bits)
    # Fija «total_pre_samples».
    total_pre_samples = n_pre * sps
    # Comprueba si len(samples) < total_pre_samples.
    if len(samples) < total_pre_samples:
        # Devuelve el valor calculado a quien invocó esta función.
        return -1, 0.0

    # Fija «step» con el resultado de «max».
    step = max(1, sps // step_divisor)
    # Fija «best_score».
    best_score = -1.0
    # Fija «best_offset».
    best_offset = -1

    # Energía mínima para descartar silencio absoluto
    rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))
    # Comprueba si rms < 0.0001.
    if rms < 1e-4:
        # Devuelve el valor calculado a quien invocó esta función.
        return -1, 0.0

    # Procesa cada «start» de «range».
    for start in range(0, len(samples) - total_pre_samples + 1, step):
        # Fija «matched».
        matched = 0.0
        # Fija «energy_ok».
        energy_ok = 0
        # Procesa cada «b_idx, expected» de «enumerate».
        for b_idx, expected in enumerate(preamble_bits):
            # Fija «seg» con la parte indicada de «samples».
            seg = samples[start + b_idx * sps : start + (b_idx + 1) * sps]
            # Fija «p0» con el resultado de «goertzel_power».
            p0 = goertzel_power(seg, freq_0, sample_rate)
            # Fija «p1» con el resultado de «goertzel_power».
            p1 = goertzel_power(seg, freq_1, sample_rate)
            # Fija «total».
            total = p0 + p1 + 1e-12
            # Comprueba si total > 1e-07.
            if total > 1e-7:
                # Actualiza «energy_ok».
                energy_ok += 1
            # Fija «detected».
            detected = 1 if p1 > p0 else 0
            # Comprueba si detected == expected.
            if detected == expected:
                # Actualiza «matched».
                matched += abs(p1 - p0) / total
        # Fija «score».
        score = matched / n_pre if energy_ok >= n_pre // 2 else 0.0
        # Comprueba si score > best_score.
        if score > best_score:
            # Fija «best_score».
            best_score = score
            # Fija «best_offset».
            best_offset = start + total_pre_samples

    # Comprueba si best_score < 0.45.
    if best_score < 0.45:
        # Devuelve «best_score» a quien invocó esta función.
        return -1, best_score
    # Devuelve «best_offset, best_score» a quien invocó esta función.
    return best_offset, best_score
