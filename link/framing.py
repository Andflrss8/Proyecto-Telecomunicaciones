"""
link/framing.py — Estructura de Trama de Enlace de Datos.

Relación con Telecomunicaciones:
Define la encapsulación de bits en tramas con:
- Delimitador de inicio (0x7E)
- Tipo de trama (DATA=0x01, ACK=0x02, NAK=0x03, TURN=0x04 para cambio half-duplex)
- Número de secuencia (1 byte)
- Longitud de carga útil (1 byte)
- Datos / Payload
- Campo de detección de errores (VRC / LRC / CRC)
- Delimitador de fin (0x7F)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from config import DetectionType
from link.error_detection import (
    check_field_length,
    compute_check_bytes,
    verify_check_bytes,
)

START_DELIMITER = 0x7E
END_DELIMITER = 0x7F

FRAME_DATA = 0x01
FRAME_ACK = 0x02
FRAME_NAK = 0x03
FRAME_TURN = 0x04  # Señal de cambio de turno en Half-Duplex

FRAME_TYPE_NAMES = {
    FRAME_DATA: "DATA",
    FRAME_ACK: "ACK",
    FRAME_NAK: "NAK",
    FRAME_TURN: "TURN",
}


@dataclass
class Frame:
    """Representación estructurada de una trama de enlace."""

    frame_type: int
    seq_num: int
    payload: bytes
    check_bytes: bytes = b""
    expected_check_bytes: bytes = b""
    valid: bool = True
    error_reason: str = ""

    @property
    def type_name(self) -> str:
        return FRAME_TYPE_NAMES.get(self.frame_type, f"0x{self.frame_type:02X}")

    def to_bytes(self, detection: DetectionType) -> bytes:
        """Serializa la trama calculando el campo de detección de errores."""
        if len(self.payload) > 255:
            raise ValueError("La carga útil de una trama no puede exceder 255 bytes.")
        header = bytes([START_DELIMITER, self.frame_type, self.seq_num & 0xFF, len(self.payload)])
        protected = bytes([self.frame_type, self.seq_num & 0xFF, len(self.payload)]) + self.payload
        check = compute_check_bytes(protected, detection)
        self.check_bytes = check
        self.expected_check_bytes = check
        return header + self.payload + check + bytes([END_DELIMITER])

    @classmethod
    def from_bytes(cls, raw: bytes, detection: DetectionType) -> "Frame":
        """
        Parsea una trama recibida y verifica su integridad con `detection`.
        Nunca lanza excepciones por tramas truncadas o corruptas: devuelve Frame(valid=False).
        """
        if len(raw) < 5:
            return cls(
                frame_type=0,
                seq_num=0,
                payload=b"",
                valid=False,
                error_reason="Trama truncada (longitud insuficiente).",
            )
        if raw[0] != START_DELIMITER:
            return cls(
                frame_type=raw[1] if len(raw) > 1 else 0,
                seq_num=raw[2] if len(raw) > 2 else 0,
                payload=b"",
                valid=False,
                error_reason=f"Delimitador de inicio inválido: 0x{raw[0]:02X}.",
            )

        frame_type = raw[1]
        seq_num = raw[2]
        payload_len = raw[3]
        chk_len = check_field_length(3 + payload_len, detection)
        expected_total = 4 + payload_len + chk_len + 1

        if len(raw) < expected_total:
            return cls(
                frame_type=frame_type,
                seq_num=seq_num,
                payload=raw[4 : 4 + payload_len],
                valid=False,
                error_reason=f"Trama incompleta: esperados {expected_total} bytes, recibidos {len(raw)}.",
            )

        payload = raw[4 : 4 + payload_len]
        rx_check = raw[4 + payload_len : 4 + payload_len + chk_len]
        end_delim = raw[4 + payload_len + chk_len]

        protected = bytes([frame_type, seq_num, payload_len]) + payload
        is_ok, calc_check = verify_check_bytes(protected, rx_check, detection)

        reason = ""
        if end_delim != END_DELIMITER:
            is_ok = False
            reason = f"Delimitador de fin inválido: 0x{end_delim:02X}."
        elif not is_ok:
            reason = (
                f"Error de {detection.upper()}: recibido 0x{rx_check.hex()}, "
                f"calculado 0x{calc_check.hex()}."
            )

        return cls(
            frame_type=frame_type,
            seq_num=seq_num,
            payload=payload,
            check_bytes=rx_check,
            expected_check_bytes=calc_check,
            valid=is_ok,
            error_reason=reason,
        )


def expected_frame_byte_length(payload_len: int, detection: DetectionType) -> int:
    """Longitud total en bytes de una trama serializada."""
    chk_len = check_field_length(3 + payload_len, detection)
    return 4 + payload_len + chk_len + 1
