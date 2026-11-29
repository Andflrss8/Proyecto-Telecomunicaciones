"""
tests/test_link_detection.py — Pruebas de tramas y detección de errores (Etapa 2).

Incluye pruebas teóricas clave:
- VRC detecta 1 bit errado pero NO detecta 2 bits errados en el mismo byte.
- LRC detecta errores simples y dobles en un byte, pero falla ante error rectangular de 4 bits.
- CRC-8, CRC-16 y CRC-32 detectan errores simples, dobles y ráfagas.
"""

import pytest

from link.error_detection import (
    compute_check_bytes,
    explain_error_detection,
    verify_check_bytes,
)
from link.framing import FRAME_DATA, Frame


@pytest.mark.parametrize(
    "method", ["ninguna", "vrc_par", "vrc_impar", "lrc", "crc8", "crc16", "crc32"]
)
def test_frame_roundtrip_all_detection_methods(method):
    payload = "Señal acústica OK".encode("utf-8")
    frame = Frame(frame_type=FRAME_DATA, seq_num=3, payload=payload)
    raw = frame.to_bytes(method)
    parsed = Frame.from_bytes(raw, method)

    assert parsed.valid is True
    assert parsed.seq_num == 3
    assert parsed.payload == payload


def test_vrc_detects_single_bit_error_but_misses_double_bit_error():
    data = b"A"  # 0x41 = 01000001
    chk = compute_check_bytes(data, "vrc_par")

    # 1 bit errado -> debe detectarse
    err1 = bytes([data[0] ^ 0x01])
    ok1, _ = verify_check_bytes(err1, chk, "vrc_par")
    assert ok1 is False

    # 2 bits errados en el mismo byte -> VRC teóricamente NO lo detecta
    err2 = bytes([data[0] ^ 0x03])
    ok2, _ = verify_check_bytes(err2, chk, "vrc_par")
    assert ok2 is True


def test_lrc_misses_rectangular_4bit_error():
    data = bytes([0b10101010, 0b11001100])
    chk = compute_check_bytes(data, "lrc")

    # Corrompemos los mismos 2 bits en ambos bytes -> la paridad por columna no cambia
    corrupted = bytes([data[0] ^ 0b00000011, data[1] ^ 0b00000011])
    ok, _ = verify_check_bytes(corrupted, chk, "lrc")
    assert ok is True


@pytest.mark.parametrize("crc_method", ["crc8", "crc16", "crc32"])
def test_crc_detects_single_double_and_burst_errors(crc_method):
    data = b"Telecomunicaciones"
    chk = compute_check_bytes(data, crc_method)

    # 2 bits errados en el mismo byte (donde VRC fallaba)
    corrupted_double = bytearray(data)
    corrupted_double[0] ^= 0x03
    ok, _ = verify_check_bytes(bytes(corrupted_double), chk, crc_method)
    assert ok is False

    # Error rectangular de 4 bits (donde LRC fallaba)
    corrupted_rect = bytearray(data)
    corrupted_rect[0] ^= 0x03
    corrupted_rect[1] ^= 0x03
    ok2, _ = verify_check_bytes(bytes(corrupted_rect), chk, crc_method)
    assert ok2 is False


def test_explain_error_detection_returns_steps():
    info = explain_error_detection(b"OK", "crc16")
    assert info["method"] == "crc16"
    assert len(info["steps"]) >= 3
    assert len(info["check_hex"]) == 4
