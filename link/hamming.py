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

# Importa annotations desde __future__.
from __future__ import annotations

# Importa Dict, List, Tuple desde typing.
from typing import Dict, List, Tuple


def encode_nibble_74(nibble: int) -> Tuple[int, Dict[str, object]]:
    """
    Codifica 4 bits (d1, d2, d3, d4) en una palabra Hamming (7,4):
    Posiciones 1-indexadas: [1:p1, 2:p2, 3:d1, 4:p4, 5:d2, 6:d3, 7:d4].
    """
    # Fija «d1».
    d1 = (nibble >> 3) & 1
    # Fija «d2».
    d2 = (nibble >> 2) & 1
    # Fija «d3».
    d3 = (nibble >> 1) & 1
    # Fija «d4».
    d4 = nibble & 1

    # Bits de paridad par en potencias de 2
    p1 = d1 ^ d2 ^ d4  # cubre posiciones 1, 3, 5, 7
    p2 = d1 ^ d3 ^ d4  # cubre posiciones 2, 3, 6, 7
    p4 = d2 ^ d3 ^ d4  # cubre posiciones 4, 5, 6, 7

    # Fija la secuencia de ceros y unos.
    bits = [p1, p2, d1, p4, d2, d3, d4]
    # Fija la palabra protegida por paridad.
    codeword = 0
    # Procesa cada «b» de la secuencia de ceros y unos.
    for b in bits:
        # Fija la palabra protegida por paridad.
        codeword = (codeword << 1) | b

    # Fija los detalles que explican el cálculo.
    trace = {
        "data_bits": f"{d1}{d2}{d3}{d4}",
        "parity_positions": {"p1(pos1)": p1, "p2(pos2)": p2, "p4(pos4)": p4},
        "codeword_7": "".join(str(b) for b in bits),
    }
    # Devuelve «codeword, trace» a quien invocó esta función.
    return codeword, trace


def decode_nibble_74(codeword: int) -> Tuple[int, Dict[str, object]]:
    """
    Decodifica una palabra Hamming (7,4) usando el síndrome s = s4*4 + s2*2 + s1.
    Si s != 0, invierte el bit en la posición s (1..7) para corregir 1 error.
    """
    # Fija la secuencia de ceros y unos.
    bits = [(codeword >> (6 - i)) & 1 for i in range(7)]
    # Posiciones 1-indexadas: p1=bits[0], p2=bits[1], d1=bits[2], p4=bits[3], d2=bits[4], d3=bits[5], d4=bits[6]
    s1 = bits[0] ^ bits[2] ^ bits[4] ^ bits[6]
    # Fija «s2».
    s2 = bits[1] ^ bits[2] ^ bits[5] ^ bits[6]
    # Fija «s4».
    s4 = bits[3] ^ bits[4] ^ bits[5] ^ bits[6]
    # Fija la posición de error que indican las paridades.
    syndrome = (s4 << 2) | (s2 << 1) | s1

    # Fija «corrected_pos».
    corrected_pos = None
    # Comprueba si syndrome != 0.
    if syndrome != 0:
        # Fija «corrected_pos».
        corrected_pos = syndrome
        # Actualiza la secuencia de ceros y unos.
        bits[syndrome - 1] ^= 1

    # Fija «nibble».
    nibble = (bits[2] << 3) | (bits[4] << 2) | (bits[5] << 1) | bits[6]
    # Fija los detalles que explican el cálculo.
    trace = {
        "syndrome": syndrome,
        "syndrome_bits": f"{s4}{s2}{s1}",
        "corrected_position": corrected_pos,
        "decoded_bits": f"{bits[2]}{bits[4]}{bits[5]}{bits[6]}",
        "double_error_detected": False,
    }
    # Devuelve «nibble, trace» a quien invocó esta función.
    return nibble, trace


def encode_nibble_84(nibble: int) -> Tuple[int, Dict[str, object]]:
    """
    Codifica 4 bits en Hamming extendido (8,4):
    [p1, p2, d1, p4, d2, d3, d4, p_global].
    """
    # Fija «cw7, trace» con el resultado de «encode_nibble_74».
    cw7, trace = encode_nibble_74(nibble)
    # Fija «p_global».
    p_global = bin(cw7).count("1") % 2
    # Fija «cw8».
    cw8 = (cw7 << 1) | p_global
    # Fija los detalles que explican el cálculo.
    trace["p_global"] = p_global
    # Fija los detalles que explican el cálculo.
    trace["codeword_8"] = f"{cw8:08b}"
    # Devuelve «cw8, trace» a quien invocó esta función.
    return cw8, trace


def decode_nibble_84(codeword: int) -> Tuple[int, Dict[str, object]]:
    """
    Decodifica Hamming extendido (8,4) SECDED:
    - syndrome == 0 y paridad_global == 0 -> sin error.
    - syndrome != 0 y paridad_global == 1 -> 1 error (corregible en posición `syndrome`).
    - syndrome != 0 y paridad_global == 0 -> 2 errores detectados (no corregible).
    - syndrome == 0 y paridad_global == 1 -> error en el bit de paridad global.
    """
    # Fija «cw7».
    cw7 = (codeword >> 1) & 0x7F
    # Fija «p_global_rx».
    p_global_rx = codeword & 1
    # Fija «overall_parity».
    overall_parity = (bin(cw7).count("1") + p_global_rx) % 2

    # Fija la secuencia de ceros y unos.
    bits = [(cw7 >> (6 - i)) & 1 for i in range(7)]
    # Fija «s1».
    s1 = bits[0] ^ bits[2] ^ bits[4] ^ bits[6]
    # Fija «s2».
    s2 = bits[1] ^ bits[2] ^ bits[5] ^ bits[6]
    # Fija «s4».
    s4 = bits[3] ^ bits[4] ^ bits[5] ^ bits[6]
    # Fija la posición de error que indican las paridades.
    syndrome = (s4 << 2) | (s2 << 1) | s1

    # Fija «corrected_pos».
    corrected_pos = None
    # Fija «double_error».
    double_error = False

    # Comprueba si syndrome != 0 and overall_parity == 1.
    if syndrome != 0 and overall_parity == 1:
        # Fija «corrected_pos».
        corrected_pos = syndrome
        # Actualiza la secuencia de ceros y unos.
        bits[syndrome - 1] ^= 1
    # Comprueba si syndrome != 0 and overall_parity == 0.
    elif syndrome != 0 and overall_parity == 0:
        # Fija «double_error».
        double_error = True
    # Comprueba si syndrome == 0 and overall_parity == 1.
    elif syndrome == 0 and overall_parity == 1:
        # Fija «corrected_pos».
        corrected_pos = 8  # Error en el bit de paridad global

    # Fija «nibble».
    nibble = (bits[2] << 3) | (bits[4] << 2) | (bits[5] << 1) | bits[6]
    # Fija los detalles que explican el cálculo.
    trace = {
        "syndrome": syndrome,
        "syndrome_bits": f"{s4}{s2}{s1}",
        "overall_parity": overall_parity,
        "corrected_position": corrected_pos,
        "decoded_bits": f"{bits[2]}{bits[4]}{bits[5]}{bits[6]}",
        "double_error_detected": double_error,
    }
    # Devuelve «nibble, trace» a quien invocó esta función.
    return nibble, trace


def encode_bytes_hamming(
    data: bytes, extended: bool = False
) -> Tuple[bytes, List[Dict[str, object]]]:
    """
    Codifica cada byte de `data` como dos palabras Hamming (nibble alto y nibble bajo).
    Cada byte original produce 2 bytes codificados (7 u 8 bits útiles por palabra).
    """
    # Fija la salida acumulada con el resultado de «bytearray».
    out = bytearray()
    # Prepara «traces» como colección vacía para acumular resultados.
    traces: List[Dict[str, object]] = []
    # Fija «fn».
    fn = encode_nibble_84 if extended else encode_nibble_74

    # Procesa cada «idx, byte» de «enumerate».
    for idx, byte in enumerate(data):
        # Fija «hi».
        hi = (byte >> 4) & 0x0F
        # Fija «lo».
        lo = byte & 0x0F
        # Fija «c_hi, t_hi» con el resultado de «fn».
        c_hi, t_hi = fn(hi)
        # Fija «c_lo, t_lo» con el resultado de «fn».
        c_lo, t_lo = fn(lo)
        # Incorpora el resultado a la salida acumulada.
        out.append(c_hi)
        # Incorpora el resultado a la salida acumulada.
        out.append(c_lo)
        # Comprueba si idx < 8.
        if idx < 8:  # Guardamos traza detallada de los primeros bytes para la UI
            t_hi["byte_index"] = idx
            # Fija «t_hi».
            t_hi["nibble"] = "alto"
            # Fija «t_lo».
            t_lo["byte_index"] = idx
            # Fija «t_lo».
            t_lo["nibble"] = "bajo"
            # Incorpora el resultado a «traces».
            traces.extend([t_hi, t_lo])

    # Devuelve «bytes, traces» a quien invocó esta función.
    return bytes(out), traces


def decode_bytes_hamming(
    encoded: bytes, extended: bool = False
) -> Tuple[bytes, Dict[str, object]]:
    """
    Decodifica bytes protegidos con Hamming (7,4) o (8,4), corrigiendo errores
    de 1 bit por nibble y reportando estadísticas y trazas de síndrome.
    """
    # Comprueba si len(encoded) % 2 != 0.
    if len(encoded) % 2 != 0:
        # Fija «encoded» con la parte indicada de «encoded».
        encoded = encoded[:-1]

    # Fija la salida acumulada con el resultado de «bytearray».
    out = bytearray()
    # Fija «corrected_count».
    corrected_count = 0
    # Fija «double_errors».
    double_errors = 0
    # Prepara «traces» como colección vacía para acumular resultados.
    traces: List[Dict[str, object]] = []
    # Fija «fn».
    fn = decode_nibble_84 if extended else decode_nibble_74

    # Procesa cada «i» de «range».
    for i in range(0, len(encoded), 2):
        # Fija «hi, t_hi» con el resultado de «fn».
        hi, t_hi = fn(encoded[i])
        # Fija «lo, t_lo» con el resultado de «fn».
        lo, t_lo = fn(encoded[i + 1])
        # Comprueba si t_hi['corrected_position'] is not None.
        if t_hi["corrected_position"] is not None:
            # Actualiza «corrected_count».
            corrected_count += 1
        # Comprueba si t_lo['corrected_position'] is not None.
        if t_lo["corrected_position"] is not None:
            # Actualiza «corrected_count».
            corrected_count += 1
        # Comprueba si t_hi['double_error_detected'].
        if t_hi["double_error_detected"]:
            # Actualiza «double_errors».
            double_errors += 1
        # Comprueba si t_lo['double_error_detected'].
        if t_lo["double_error_detected"]:
            # Actualiza «double_errors».
            double_errors += 1
        # Incorpora el resultado a la salida acumulada.
        out.append((hi << 4) | lo)
        # Comprueba si len(traces) < 16.
        if len(traces) < 16:
            # Incorpora el resultado a «traces».
            traces.extend([t_hi, t_lo])

    # Fija «summary».
    summary = {
        "extended": extended,
        "corrected_bits": corrected_count,
        "double_errors_detected": double_errors,
        "traces": traces,
    }
    # Devuelve «bytes, summary» a quien invocó esta función.
    return bytes(out), summary
