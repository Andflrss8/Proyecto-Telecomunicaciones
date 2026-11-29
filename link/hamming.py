"""
link/hamming.py — Código de Hamming (7,4) y Hamming Extendido (8,4) SECDED.

Relación con Telecomunicaciones:
- Distancia de Hamming mínima d_min:
  * Hamming (7,4) tiene d_min = 3 -> detecta hasta d-1 = 2 errores y corrige
    hasta floor((d-1)/2) = 1 error por cada nibble de 4 bits.
  * Hamming extendido (8,4) agrega un bit de paridad global -> d_min = 4 ->
    corrige 1 error y detecta 2 errores (SECDED) sin corregir en falso.
- Implementado bit a bit de forma explícita para mostrar posiciones de paridad,
  cálculo de síndrome y bit corregido en la interfaz.
"""

from __future__ import annotations

from typing import Dict, List, Tuple


def encode_nibble_74(nibble: int) -> Tuple[int, Dict[str, object]]:
    """
    Codifica 4 bits (d1, d2, d3, d4) en una palabra Hamming (7,4):
    Posiciones 1-indexadas: [1:p1, 2:p2, 3:d1, 4:p4, 5:d2, 6:d3, 7:d4].
    """
    d1 = (nibble >> 3) & 1
    d2 = (nibble >> 2) & 1
    d3 = (nibble >> 1) & 1
    d4 = nibble & 1

    # Bits de paridad par en potencias de 2
    p1 = d1 ^ d2 ^ d4  # cubre posiciones 1, 3, 5, 7
    p2 = d1 ^ d3 ^ d4  # cubre posiciones 2, 3, 6, 7
    p4 = d2 ^ d3 ^ d4  # cubre posiciones 4, 5, 6, 7

    bits = [p1, p2, d1, p4, d2, d3, d4]
    codeword = 0
    for b in bits:
        codeword = (codeword << 1) | b

    trace = {
        "data_bits": f"{d1}{d2}{d3}{d4}",
        "parity_positions": {"p1(pos1)": p1, "p2(pos2)": p2, "p4(pos4)": p4},
        "codeword_7": "".join(str(b) for b in bits),
    }
    return codeword, trace


def decode_nibble_74(codeword: int) -> Tuple[int, Dict[str, object]]:
    """
    Decodifica una palabra Hamming (7,4) usando el síndrome s = s4*4 + s2*2 + s1.
    Si s != 0, invierte el bit en la posición s (1..7) para corregir 1 error.
    """
    bits = [(codeword >> (6 - i)) & 1 for i in range(7)]
    # Posiciones 1-indexadas: p1=bits[0], p2=bits[1], d1=bits[2], p4=bits[3], d2=bits[4], d3=bits[5], d4=bits[6]
    s1 = bits[0] ^ bits[2] ^ bits[4] ^ bits[6]
    s2 = bits[1] ^ bits[2] ^ bits[5] ^ bits[6]
    s4 = bits[3] ^ bits[4] ^ bits[5] ^ bits[6]
    syndrome = (s4 << 2) | (s2 << 1) | s1

    corrected_pos = None
    if syndrome != 0:
        corrected_pos = syndrome
        bits[syndrome - 1] ^= 1

    nibble = (bits[2] << 3) | (bits[4] << 2) | (bits[5] << 1) | bits[6]
    trace = {
        "syndrome": syndrome,
        "syndrome_bits": f"{s4}{s2}{s1}",
        "corrected_position": corrected_pos,
        "decoded_bits": f"{bits[2]}{bits[4]}{bits[5]}{bits[6]}",
        "double_error_detected": False,
    }
    return nibble, trace


def encode_nibble_84(nibble: int) -> Tuple[int, Dict[str, object]]:
    """
    Codifica 4 bits en Hamming extendido (8,4):
    [p1, p2, d1, p4, d2, d3, d4, p_global].
    """
    cw7, trace = encode_nibble_74(nibble)
    p_global = bin(cw7).count("1") % 2
    cw8 = (cw7 << 1) | p_global
    trace["p_global"] = p_global
    trace["codeword_8"] = f"{cw8:08b}"
    return cw8, trace


def decode_nibble_84(codeword: int) -> Tuple[int, Dict[str, object]]:
    """
    Decodifica Hamming extendido (8,4) SECDED:
    - syndrome == 0 y paridad_global == 0 -> sin error.
    - syndrome != 0 y paridad_global == 1 -> 1 error (corregible en posición `syndrome`).
    - syndrome != 0 y paridad_global == 0 -> 2 errores detectados (no corregible).
    - syndrome == 0 y paridad_global == 1 -> error en el bit de paridad global.
    """
    cw7 = (codeword >> 1) & 0x7F
    p_global_rx = codeword & 1
    overall_parity = (bin(cw7).count("1") + p_global_rx) % 2

    bits = [(cw7 >> (6 - i)) & 1 for i in range(7)]
    s1 = bits[0] ^ bits[2] ^ bits[4] ^ bits[6]
    s2 = bits[1] ^ bits[2] ^ bits[5] ^ bits[6]
    s4 = bits[3] ^ bits[4] ^ bits[5] ^ bits[6]
    syndrome = (s4 << 2) | (s2 << 1) | s1

    corrected_pos = None
    double_error = False

    if syndrome != 0 and overall_parity == 1:
        corrected_pos = syndrome
        bits[syndrome - 1] ^= 1
    elif syndrome != 0 and overall_parity == 0:
        double_error = True
    elif syndrome == 0 and overall_parity == 1:
        corrected_pos = 8  # Error en el bit de paridad global

    nibble = (bits[2] << 3) | (bits[4] << 2) | (bits[5] << 1) | bits[6]
    trace = {
        "syndrome": syndrome,
        "syndrome_bits": f"{s4}{s2}{s1}",
        "overall_parity": overall_parity,
        "corrected_position": corrected_pos,
        "decoded_bits": f"{bits[2]}{bits[4]}{bits[5]}{bits[6]}",
        "double_error_detected": double_error,
    }
    return nibble, trace


def encode_bytes_hamming(
    data: bytes, extended: bool = False
) -> Tuple[bytes, List[Dict[str, object]]]:
    """
    Codifica cada byte de `data` como dos palabras Hamming (nibble alto y nibble bajo).
    Cada byte original produce 2 bytes codificados (7 u 8 bits útiles por palabra).
    """
    out = bytearray()
    traces: List[Dict[str, object]] = []
    fn = encode_nibble_84 if extended else encode_nibble_74

    for idx, byte in enumerate(data):
        hi = (byte >> 4) & 0x0F
        lo = byte & 0x0F
        c_hi, t_hi = fn(hi)
        c_lo, t_lo = fn(lo)
        out.append(c_hi)
        out.append(c_lo)
        if idx < 8:  # Guardamos traza detallada de los primeros bytes para la UI
            t_hi["byte_index"] = idx
            t_hi["nibble"] = "alto"
            t_lo["byte_index"] = idx
            t_lo["nibble"] = "bajo"
            traces.extend([t_hi, t_lo])

    return bytes(out), traces


def decode_bytes_hamming(
    encoded: bytes, extended: bool = False
) -> Tuple[bytes, Dict[str, object]]:
    """
    Decodifica bytes protegidos con Hamming (7,4) o (8,4), corrigiendo errores
    de 1 bit por nibble y reportando estadísticas y trazas de síndrome.
    """
    if len(encoded) % 2 != 0:
        encoded = encoded[:-1]

    out = bytearray()
    corrected_count = 0
    double_errors = 0
    traces: List[Dict[str, object]] = []
    fn = decode_nibble_84 if extended else decode_nibble_74

    for i in range(0, len(encoded), 2):
        hi, t_hi = fn(encoded[i])
        lo, t_lo = fn(encoded[i + 1])
        if t_hi["corrected_position"] is not None:
            corrected_count += 1
        if t_lo["corrected_position"] is not None:
            corrected_count += 1
        if t_hi["double_error_detected"]:
            double_errors += 1
        if t_lo["double_error_detected"]:
            double_errors += 1
        out.append((hi << 4) | lo)
        if len(traces) < 16:
            traces.extend([t_hi, t_lo])

    summary = {
        "extended": extended,
        "corrected_bits": corrected_count,
        "double_errors_detected": double_errors,
        "traces": traces,
    }
    return bytes(out), summary
