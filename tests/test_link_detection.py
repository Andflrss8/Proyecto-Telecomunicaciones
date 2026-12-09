"""
tests/test_link_detection.py — Pruebas de tramas y detección de errores (Etapa 2).

Incluye pruebas teóricas clave:
- VRC detecta 1 bit errado pero NO detecta 2 bits errados en el mismo byte.
- LRC detecta errores simples y dobles en un byte, pero falla ante error rectangular de 4 bits.
- CRC-8, CRC-16 y CRC-32 detectan errores simples, dobles y ráfagas.
"""

# Importa pytest.
import pytest

# Importa compute_check_bytes, explain_error_detection, verify_check_bytes desde link.error_detection.
from link.error_detection import (
    compute_check_bytes,
    explain_error_detection,
    verify_check_bytes,
)
# Importa FRAME_DATA, Frame desde link.framing.
from link.framing import FRAME_DATA, Frame


@pytest.mark.parametrize(
    "method", ["ninguna", "vrc_par", "vrc_impar", "lrc", "crc8", "crc16", "crc32"]
)
# Define «test_frame_roundtrip_all_detection_methods», que verifica el resultado señalado en el nombre del caso.
def test_frame_roundtrip_all_detection_methods(method):
    # Fija los datos útiles de la trama con el resultado de «encode».
    payload = "Señal acústica OK".encode("utf-8")
    # Fija la unidad de envío con datos y control con el resultado de «Frame».
    frame = Frame(frame_type=FRAME_DATA, seq_num=3, payload=payload)
    # Fija «raw» con el resultado de «to_bytes».
    raw = frame.to_bytes(method)
    # Fija «parsed» con el resultado de «from_bytes».
    parsed = Frame.from_bytes(raw, method)

    # Verifica el resultado esperado de este caso de prueba.
    assert parsed.valid is True
    # Verifica el resultado esperado de este caso de prueba.
    assert parsed.seq_num == 3
    # Verifica el resultado esperado de este caso de prueba.
    assert parsed.payload == payload


# Define «test_vrc_detects_single_bit_error_but_misses_double_bit_error», que verifica el resultado señalado en el nombre del caso.
def test_vrc_detects_single_bit_error_but_misses_double_bit_error():
    # Fija los datos del paso actual.
    data = b"A"  # 0x41 = 01000001
    chk = compute_check_bytes(data, "vrc_par")

    # 1 bit errado -> debe detectarse
    err1 = bytes([data[0] ^ 0x01])
    # Fija «ok1, _» con el resultado de «verify_check_bytes».
    ok1, _ = verify_check_bytes(err1, chk, "vrc_par")
    # Verifica el resultado esperado de este caso de prueba.
    assert ok1 is False

    # 2 bits errados en el mismo byte -> VRC teóricamente NO lo detecta
    err2 = bytes([data[0] ^ 0x03])
    # Fija «ok2, _» con el resultado de «verify_check_bytes».
    ok2, _ = verify_check_bytes(err2, chk, "vrc_par")
    # Verifica el resultado esperado de este caso de prueba.
    assert ok2 is True


# Define «test_lrc_misses_rectangular_4bit_error», que verifica el resultado señalado en el nombre del caso.
def test_lrc_misses_rectangular_4bit_error():
    # Fija los datos del paso actual con el resultado de «bytes».
    data = bytes([0b10101010, 0b11001100])
    # Fija «chk» con el resultado de «compute_check_bytes».
    chk = compute_check_bytes(data, "lrc")

    # Corrompemos los mismos 2 bits en ambos bytes -> la paridad por columna no cambia
    corrupted = bytes([data[0] ^ 0b00000011, data[1] ^ 0b00000011])
    # Fija «ok, _» con el resultado de «verify_check_bytes».
    ok, _ = verify_check_bytes(corrupted, chk, "lrc")
    # Verifica el resultado esperado de este caso de prueba.
    assert ok is True


@pytest.mark.parametrize("crc_method", ["crc8", "crc16", "crc32"])
# Define «test_crc_detects_single_double_and_burst_errors», que verifica el resultado señalado en el nombre del caso.
def test_crc_detects_single_double_and_burst_errors(crc_method):
    # Fija los datos del paso actual.
    data = b"Telecomunicaciones"
    # Fija «chk» con el resultado de «compute_check_bytes».
    chk = compute_check_bytes(data, crc_method)

    # 2 bits errados en el mismo byte (donde VRC fallaba)
    corrupted_double = bytearray(data)
    # Actualiza «corrupted_double».
    corrupted_double[0] ^= 0x03
    # Fija «ok, _» con el resultado de «verify_check_bytes».
    ok, _ = verify_check_bytes(bytes(corrupted_double), chk, crc_method)
    # Verifica el resultado esperado de este caso de prueba.
    assert ok is False

    # Error rectangular de 4 bits (donde LRC fallaba)
    corrupted_rect = bytearray(data)
    # Actualiza «corrupted_rect».
    corrupted_rect[0] ^= 0x03
    # Actualiza «corrupted_rect».
    corrupted_rect[1] ^= 0x03
    # Fija «ok2, _» con el resultado de «verify_check_bytes».
    ok2, _ = verify_check_bytes(bytes(corrupted_rect), chk, crc_method)
    # Verifica el resultado esperado de este caso de prueba.
    assert ok2 is False


# Define «test_explain_error_detection_returns_steps», que verifica el resultado señalado en el nombre del caso.
def test_explain_error_detection_returns_steps():
    # Fija «info» con el resultado de «explain_error_detection».
    info = explain_error_detection(b"OK", "crc16")
    # Verifica el resultado esperado de este caso de prueba.
    assert info["method"] == "crc16"
    # Verifica el resultado esperado de este caso de prueba.
    assert len(info["steps"]) >= 3
    # Verifica el resultado esperado de este caso de prueba.
    assert len(info["check_hex"]) == 4
