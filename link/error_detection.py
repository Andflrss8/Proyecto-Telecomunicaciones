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

# Importa annotations desde __future__.
from __future__ import annotations

# Importa math.
import math
# Importa Dict, List, Tuple desde typing.
from typing import Dict, List, Tuple

# Importa DetectionType desde config.
from config import DetectionType

# Polinomios generadores estándar (sin el bit implícito de grado máximo)
CRC_SPECS: Dict[str, Tuple[int, int, str]] = {
    "crc8": (8, 0x07, "x^8 + x^2 + x + 1"),
    "crc16": (16, 0x1021, "x^16 + x^12 + x^5 + 1"),
    "crc32": (32, 0x04C11DB7, "x^32 + x^26 + x^23 + x^22 + x^16 + x^12 + x^11 + x^10 + x^8 + x^7 + x^5 + x^4 + x^2 + x + 1"),
}


# Define «_bytes_to_bitstring», que agrupa este paso para reutilizarlo dentro del módulo.
def _bytes_to_bitstring(data: bytes) -> str:
    # Devuelve «join» a quien invocó esta función.
    return "".join(f"{b:08b}" for b in data)


def compute_vrc_bits(data: bytes, even: bool = True) -> List[int]:
    """Calcula un bit de paridad (par o impar) por cada byte de `data`."""
    # Prepara «parity_bits» como colección vacía para acumular resultados.
    parity_bits: List[int] = []
    # Procesa cada «byte» de los datos del paso actual.
    for byte in data:
        # Fija «ones» con el resultado de «count».
        ones = bin(byte).count("1")
        # Comprueba si even.
        if even:
            # Paridad par: total de unos (datos + paridad) debe ser par
            parity_bits.append(ones % 2)
        else:
            # Paridad impar: total de unos debe ser impar
            parity_bits.append((ones + 1) % 2)
    # Devuelve «parity_bits» a quien invocó esta función.
    return parity_bits


def pack_bits(bits: List[int]) -> bytes:
    """Empaqueta una lista de bits en bytes (relleno con ceros al final)."""
    # Comprueba si not bits.
    if not bits:
        # Devuelve el valor calculado a quien invocó esta función.
        return b""
    # Fija «n_bytes» con el resultado de «ceil».
    n_bytes = math.ceil(len(bits) / 8)
    # Fija la salida acumulada con el resultado de «bytearray».
    out = bytearray(n_bytes)
    # Procesa cada «idx, bit» de «enumerate».
    for idx, bit in enumerate(bits):
        # Comprueba si bit.
        if bit:
            # Actualiza la salida acumulada.
            out[idx // 8] |= 1 << (7 - (idx % 8))
    # Devuelve «bytes» a quien invocó esta función.
    return bytes(out)


def unpack_bits(data: bytes, count: int) -> List[int]:
    """Extrae exactamente `count` bits de `data`."""
    # Prepara la secuencia de ceros y unos como colección vacía para acumular resultados.
    bits: List[int] = []
    # Procesa cada «i» de «range».
    for i in range(count):
        # Fija «byte» con la parte indicada de los datos del paso actual.
        byte = data[i // 8]
        # Incorpora el resultado a la secuencia de ceros y unos.
        bits.append((byte >> (7 - (i % 8))) & 1)
    # Devuelve la secuencia de ceros y unos a quien invocó esta función.
    return bits


def compute_lrc(data: bytes) -> int:
    """Calcula el byte LRC como XOR longitudinal de todos los bytes."""
    # Fija «lrc».
    lrc = 0
    # Procesa cada «byte» de los datos del paso actual.
    for byte in data:
        # Actualiza «lrc».
        lrc ^= byte
    # Devuelve «lrc» a quien invocó esta función.
    return lrc


def compute_crc_manual(data: bytes, variant: str) -> int:
    """
    Calcula el CRC mediante división polinomial binaria módulo 2 paso a paso.
    No utiliza librerías externas para que el algoritmo sea 100% explicable.
    """
    # Comprueba si variant not in CRC_SPECS.
    if variant not in CRC_SPECS:
        # Detiene este flujo y comunica la causa del error al llamador.
        raise ValueError(f"Variante CRC desconocida: {variant}")
    # Fija «width, poly, _» con la parte indicada de «CRC_SPECS».
    width, poly, _ = CRC_SPECS[variant]
    # Fija «mask».
    mask = (1 << width) - 1
    # Fija «top_bit».
    top_bit = 1 << (width - 1)

    # Fija el residuo de la comprobación.
    crc = 0
    # Procesa cada «byte» de los datos del paso actual.
    for byte in data:
        # Actualiza el residuo de la comprobación.
        crc ^= byte << (width - 8)
        # Procesa cada «_» de «range».
        for _ in range(8):
            # Comprueba si crc & top_bit.
            if crc & top_bit:
                # Fija el residuo de la comprobación.
                crc = ((crc << 1) ^ poly) & mask
            else:
                # Fija el residuo de la comprobación.
                crc = (crc << 1) & mask
    # Devuelve el residuo de la comprobación a quien invocó esta función.
    return crc


def explain_error_detection(data: bytes, method: DetectionType) -> Dict[str, object]:
    """
    Genera una explicación paso a paso (para mostrar en la interfaz web) del cálculo
    de VRC, LRC o CRC (incluyendo división binaria visible para CRC).
    """
    # Comprueba si method == 'ninguna'.
    if method == "ninguna":
        # Devuelve el valor calculado a quien invocó esta función.
        return {"method": "ninguna", "steps": ["Sin detección de errores activa."], "check_hex": ""}

    # Comprueba si method in ('vrc_par', 'vrc_impar').
    if method in ("vrc_par", "vrc_impar"):
        # Fija «even».
        even = method == "vrc_par"
        # Fija la secuencia de ceros y unos con el resultado de «compute_vrc_bits».
        bits = compute_vrc_bits(data, even=even)
        # Prepara «rows» como colección vacía para acumular resultados.
        rows = []
        # Procesa cada «idx, b, p» de «enumerate».
        for idx, (b, p) in enumerate(zip(data, bits)):
            # Fija «ones» con el resultado de «count».
            ones = bin(b).count("1")
            # Incorpora el resultado a «rows».
            rows.append(
                f"Byte[{idx}] 0x{b:02X} ({b:08b}) -> {ones} unos -> bit paridad ({'par' if even else 'impar'}) = {p}"
            )
        # Fija «packed» con el resultado de «pack_bits».
        packed = pack_bits(bits)
        # Devuelve el valor calculado a quien invocó esta función.
        return {
            "method": method,
            "steps": rows,
            "parity_bits": "".join(str(x) for x in bits),
            "check_hex": packed.hex(),
        }

    # Comprueba si method == 'lrc'.
    if method == "lrc":
        # Fija «lrc» con el resultado de «compute_lrc».
        lrc = compute_lrc(data)
        # Fija «rows».
        rows = [f"Byte[{i}] = {b:08b} (0x{b:02X})" for i, b in enumerate(data)]
        # Incorpora el resultado a «rows».
        rows.append(f"XOR acumulado (LRC) = {lrc:08b} (0x{lrc:02X})")
        # Devuelve el valor calculado a quien invocó esta función.
        return {"method": "lrc", "steps": rows, "check_hex": f"{lrc:02x}"}

    # CRC paso a paso con división binaria sobre los primeros bits (o todo el mensaje si es corto)
    width, poly, poly_str = CRC_SPECS[method]
    # Fija «crc_val» con el resultado de «compute_crc_manual».
    crc_val = compute_crc_manual(data, method)
    # Fija «full_poly».
    full_poly = (1 << width) | poly
    # Fija «poly_bits».
    poly_bits = f"{full_poly:0{width + 1}b}"

    # División binaria explícita sobre un fragmento representativo (hasta 8 bytes para legibilidad)
    sample_data = data[:8]
    # Fija «dividend_bits».
    dividend_bits = _bytes_to_bitstring(sample_data) + ("0" * width)
    # Fija «reg» con el resultado de «list».
    reg = list(int(c) for c in dividend_bits)
    # Fija «div_steps».
    div_steps: List[str] = [
        f"Polinomio G(x): {poly_str} -> {poly_bits}",
        f"Dividendo (M(x) * x^{width}): {dividend_bits}",
    ]
    # Fija «poly_arr».
    poly_arr = [int(c) for c in poly_bits]
    # Fija «n_data_bits».
    n_data_bits = len(sample_data) * 8
    # Procesa cada «i» de «range».
    for i in range(n_data_bits):
        # Comprueba si reg[i] == 1.
        if reg[i] == 1:
            # Procesa cada «j» de «range».
            for j in range(width + 1):
                # Actualiza «reg» con la parte indicada de «poly_arr».
                reg[i + j] ^= poly_arr[j]
            # Comprueba si len(div_steps) < 18.
            if len(div_steps) < 18:
                # Fija «window_str» con el resultado de «join».
                window_str = "".join(str(x) for x in reg[i : i + width + 1])
                # Incorpora el resultado a «div_steps».
                div_steps.append(f"Paso bit {i:02d}: bit=1 -> XOR con G(x) -> ventana={window_str}")
        else:
            # Comprueba si len(div_steps) < 18.
            if len(div_steps) < 18:
                # Incorpora el resultado a «div_steps».
                div_steps.append(f"Paso bit {i:02d}: bit=0 -> desplazar")

    # Fija «rem_sample» con el resultado de «join».
    rem_sample = "".join(str(x) for x in reg[n_data_bits:])
    # Comprueba si len(data) > 8.
    if len(data) > 8:
        # Incorpora el resultado a «div_steps».
        div_steps.append(f"... (división abreviada a 8 bytes; CRC completo calculado sobre {len(data)} bytes)")
    else:
        # Incorpora el resultado a «div_steps».
        div_steps.append(f"Residuo final (CRC): {rem_sample} (0x{crc_val:0{width // 4}X})")

    # Devuelve el valor calculado a quien invocó esta función.
    return {
        "method": method,
        "polynomial": poly_str,
        "polynomial_bin": poly_bits,
        "steps": div_steps,
        "check_hex": f"{crc_val:0{width // 4}x}",
    }


def check_field_length(payload_len: int, method: DetectionType) -> int:
    """Devuelve el tamaño en bytes del campo de detección de errores."""
    # Comprueba si method == 'ninguna'.
    if method == "ninguna":
        # Devuelve el valor calculado a quien invocó esta función.
        return 0
    # Comprueba si method in ('vrc_par', 'vrc_impar').
    if method in ("vrc_par", "vrc_impar"):
        # Devuelve «ceil» a quien invocó esta función.
        return math.ceil(payload_len / 8)
    # Comprueba si method == 'lrc'.
    if method == "lrc":
        # Devuelve el valor calculado a quien invocó esta función.
        return 1
    # Comprueba si method == 'crc8'.
    if method == "crc8":
        # Devuelve el valor calculado a quien invocó esta función.
        return 1
    # Comprueba si method == 'crc16'.
    if method == "crc16":
        # Devuelve el valor calculado a quien invocó esta función.
        return 2
    # Comprueba si method == 'crc32'.
    if method == "crc32":
        # Devuelve el valor calculado a quien invocó esta función.
        return 4
    # Detiene este flujo y comunica la causa del error al llamador.
    raise ValueError(f"Método de detección desconocido: {method}")


def compute_check_bytes(data: bytes, method: DetectionType) -> bytes:
    """Calcula los bytes del campo de detección de errores para `data`."""
    # Comprueba si method == 'ninguna'.
    if method == "ninguna":
        # Devuelve el valor calculado a quien invocó esta función.
        return b""
    # Comprueba si method == 'vrc_par'.
    if method == "vrc_par":
        # Devuelve «pack_bits» a quien invocó esta función.
        return pack_bits(compute_vrc_bits(data, even=True))
    # Comprueba si method == 'vrc_impar'.
    if method == "vrc_impar":
        # Devuelve «pack_bits» a quien invocó esta función.
        return pack_bits(compute_vrc_bits(data, even=False))
    # Comprueba si method == 'lrc'.
    if method == "lrc":
        # Devuelve «bytes» a quien invocó esta función.
        return bytes([compute_lrc(data)])
    # Comprueba si method in ('crc8', 'crc16', 'crc32').
    if method in ("crc8", "crc16", "crc32"):
        # Fija «width» con la parte indicada de «CRC_SPECS».
        width = CRC_SPECS[method][0]
        # Fija «val» con el resultado de «compute_crc_manual».
        val = compute_crc_manual(data, method)
        # Devuelve «to_bytes» a quien invocó esta función.
        return val.to_bytes(width // 8, byteorder="big")
    # Detiene este flujo y comunica la causa del error al llamador.
    raise ValueError(f"Método de detección desconocido: {method}")


def verify_check_bytes(data: bytes, received_check: bytes, method: DetectionType) -> Tuple[bool, bytes]:
    """
    Verifica si `received_check` coincide con el cálculo local sobre `data`.
    Retorna (es_valido, check_calculado_bytes).
    """
    # Fija «expected» con el resultado de «compute_check_bytes».
    expected = compute_check_bytes(data, method)
    # Devuelve «expected» a quien invocó esta función.
    return expected == received_check, expected
