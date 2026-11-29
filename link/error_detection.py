"""
link/error_detection.py — Detección de Errores Implementada a Mano (VRC, LRC, CRC).

Relación con Telecomunicaciones:
- VRC (Vertical Redundancy Check): agrega 1 bit de paridad (par o impar) por cada
  carácter/byte. Detecta un número impar de bits errados, pero FALLA si ocurren
  2 (o cualquier número par) bits errados en el mismo byte.
- LRC (Longitudinal Redundancy Check): calcula un byte de paridad longitudinal
  (XOR columna por columna de todos los bytes del bloque). Junto con VRC mejora
  la detección, aunque aún puede fallar ante errores rectangulares de 4 bits.
- CRC (Cyclic Redundancy Check): trata la secuencia de bits como un polinomio sobre
  GF(2) y lo divide módulo 2 entre un polinomio generador G(x). El residuo es el CRC.
  Detecta todos los errores simples, dobles, impares y ráfagas de longitud <= grado(G).
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from config import DetectionType

# Polinomios generadores estándar (sin el bit implícito de grado máximo)
CRC_SPECS: Dict[str, Tuple[int, int, str]] = {
    "crc8": (8, 0x07, "x^8 + x^2 + x + 1"),
    "crc16": (16, 0x1021, "x^16 + x^12 + x^5 + 1"),
    "crc32": (32, 0x04C11DB7, "x^32 + x^26 + x^23 + x^22 + x^16 + x^12 + x^11 + x^10 + x^8 + x^7 + x^5 + x^4 + x^2 + x + 1"),
}


def _bytes_to_bitstring(data: bytes) -> str:
    return "".join(f"{b:08b}" for b in data)


def compute_vrc_bits(data: bytes, even: bool = True) -> List[int]:
    """Calcula un bit de paridad (par o impar) por cada byte de `data`."""
    parity_bits: List[int] = []
    for byte in data:
        ones = bin(byte).count("1")
        if even:
            # Paridad par: total de unos (datos + paridad) debe ser par
            parity_bits.append(ones % 2)
        else:
            # Paridad impar: total de unos debe ser impar
            parity_bits.append((ones + 1) % 2)
    return parity_bits


def pack_bits(bits: List[int]) -> bytes:
    """Empaqueta una lista de bits en bytes (relleno con ceros al final)."""
    if not bits:
        return b""
    n_bytes = math.ceil(len(bits) / 8)
    out = bytearray(n_bytes)
    for idx, bit in enumerate(bits):
        if bit:
            out[idx // 8] |= 1 << (7 - (idx % 8))
    return bytes(out)


def unpack_bits(data: bytes, count: int) -> List[int]:
    """Extrae exactamente `count` bits de `data`."""
    bits: List[int] = []
    for i in range(count):
        byte = data[i // 8]
        bits.append((byte >> (7 - (i % 8))) & 1)
    return bits


def compute_lrc(data: bytes) -> int:
    """Calcula el byte LRC como XOR longitudinal de todos los bytes."""
    lrc = 0
    for byte in data:
        lrc ^= byte
    return lrc


def compute_crc_manual(data: bytes, variant: str) -> int:
    """
    Calcula el CRC mediante división polinomial binaria módulo 2 paso a paso.
    No utiliza librerías externas para que el algoritmo sea 100% explicable.
    """
    if variant not in CRC_SPECS:
        raise ValueError(f"Variante CRC desconocida: {variant}")
    width, poly, _ = CRC_SPECS[variant]
    mask = (1 << width) - 1
    top_bit = 1 << (width - 1)

    crc = 0
    for byte in data:
        crc ^= byte << (width - 8)
        for _ in range(8):
            if crc & top_bit:
                crc = ((crc << 1) ^ poly) & mask
            else:
                crc = (crc << 1) & mask
    return crc


def explain_error_detection(data: bytes, method: DetectionType) -> Dict[str, object]:
    """
    Genera una explicación paso a paso (para mostrar en la interfaz web) del cálculo
    de VRC, LRC o CRC (incluyendo división binaria visible para CRC).
    """
    if method == "ninguna":
        return {"method": "ninguna", "steps": ["Sin detección de errores activa."], "check_hex": ""}

    if method in ("vrc_par", "vrc_impar"):
        even = method == "vrc_par"
        bits = compute_vrc_bits(data, even=even)
        rows = []
        for idx, (b, p) in enumerate(zip(data, bits)):
            ones = bin(b).count("1")
            rows.append(
                f"Byte[{idx}] 0x{b:02X} ({b:08b}) -> {ones} unos -> bit paridad ({'par' if even else 'impar'}) = {p}"
            )
        packed = pack_bits(bits)
        return {
            "method": method,
            "steps": rows,
            "parity_bits": "".join(str(x) for x in bits),
            "check_hex": packed.hex(),
        }

    if method == "lrc":
        lrc = compute_lrc(data)
        rows = [f"Byte[{i}] = {b:08b} (0x{b:02X})" for i, b in enumerate(data)]
        rows.append(f"XOR acumulado (LRC) = {lrc:08b} (0x{lrc:02X})")
        return {"method": "lrc", "steps": rows, "check_hex": f"{lrc:02x}"}

    # CRC paso a paso con división binaria sobre los primeros bits (o todo el mensaje si es corto)
    width, poly, poly_str = CRC_SPECS[method]
    crc_val = compute_crc_manual(data, method)
    full_poly = (1 << width) | poly
    poly_bits = f"{full_poly:0{width + 1}b}"

    # División binaria explícita sobre un fragmento representativo (hasta 8 bytes para legibilidad)
    sample_data = data[:8]
    dividend_bits = _bytes_to_bitstring(sample_data) + ("0" * width)
    reg = list(int(c) for c in dividend_bits)
    div_steps: List[str] = [
        f"Polinomio G(x): {poly_str} -> {poly_bits}",
        f"Dividendo (M(x) * x^{width}): {dividend_bits}",
    ]
    poly_arr = [int(c) for c in poly_bits]
    n_data_bits = len(sample_data) * 8
    for i in range(n_data_bits):
        if reg[i] == 1:
            for j in range(width + 1):
                reg[i + j] ^= poly_arr[j]
            if len(div_steps) < 18:
                window_str = "".join(str(x) for x in reg[i : i + width + 1])
                div_steps.append(f"Paso bit {i:02d}: bit=1 -> XOR con G(x) -> ventana={window_str}")
        else:
            if len(div_steps) < 18:
                div_steps.append(f"Paso bit {i:02d}: bit=0 -> desplazar")

    rem_sample = "".join(str(x) for x in reg[n_data_bits:])
    if len(data) > 8:
        div_steps.append(f"... (división abreviada a 8 bytes; CRC completo calculado sobre {len(data)} bytes)")
    else:
        div_steps.append(f"Residuo final (CRC): {rem_sample} (0x{crc_val:0{width // 4}X})")

    return {
        "method": method,
        "polynomial": poly_str,
        "polynomial_bin": poly_bits,
        "steps": div_steps,
        "check_hex": f"{crc_val:0{width // 4}x}",
    }


def check_field_length(payload_len: int, method: DetectionType) -> int:
    """Devuelve el tamaño en bytes del campo de detección de errores."""
    if method == "ninguna":
        return 0
    if method in ("vrc_par", "vrc_impar"):
        return math.ceil(payload_len / 8)
    if method == "lrc":
        return 1
    if method == "crc8":
        return 1
    if method == "crc16":
        return 2
    if method == "crc32":
        return 4
    raise ValueError(f"Método de detección desconocido: {method}")


def compute_check_bytes(data: bytes, method: DetectionType) -> bytes:
    """Calcula los bytes del campo de detección de errores para `data`."""
    if method == "ninguna":
        return b""
    if method == "vrc_par":
        return pack_bits(compute_vrc_bits(data, even=True))
    if method == "vrc_impar":
        return pack_bits(compute_vrc_bits(data, even=False))
    if method == "lrc":
        return bytes([compute_lrc(data)])
    if method in ("crc8", "crc16", "crc32"):
        width = CRC_SPECS[method][0]
        val = compute_crc_manual(data, method)
        return val.to_bytes(width // 8, byteorder="big")
    raise ValueError(f"Método de detección desconocido: {method}")


def verify_check_bytes(data: bytes, received_check: bytes, method: DetectionType) -> Tuple[bool, bytes]:
    """
    Verifica si `received_check` coincide con el cálculo local sobre `data`.
    Retorna (es_valido, check_calculado_bytes).
    """
    expected = compute_check_bytes(data, method)
    return expected == received_check, expected
