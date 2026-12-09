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

# Importa annotations desde __future__.
from __future__ import annotations

# Importa dataclass desde dataclasses.
from dataclasses import dataclass
# Importa Tuple desde typing.
from typing import Tuple

# Importa DetectionType desde config.
from config import DetectionType
# Importa check_field_length, compute_check_bytes, verify_check_bytes desde link.error_detection.
from link.error_detection import (
    check_field_length,
    compute_check_bytes,
    verify_check_bytes,
)

# Fija «START_DELIMITER».
START_DELIMITER = 0x7E
# Fija «END_DELIMITER».
END_DELIMITER = 0x7F

# Fija «FRAME_DATA».
FRAME_DATA = 0x01
# Fija «FRAME_ACK».
FRAME_ACK = 0x02
# Fija «FRAME_NAK».
FRAME_NAK = 0x03
# Fija «FRAME_TURN».
FRAME_TURN = 0x04  # Señal de cambio de turno en Half-Duplex

# Fija «FRAME_TYPE_NAMES».
FRAME_TYPE_NAMES = {
    FRAME_DATA: "DATA",
    FRAME_ACK: "ACK",
    FRAME_NAK: "NAK",
    FRAME_TURN: "TURN",
}


@dataclass
class Frame:
    """Representación estructurada de una trama de enlace."""

    # Fija «frame_type».
    frame_type: int
    # Fija «seq_num».
    seq_num: int
    # Fija los datos útiles de la trama.
    payload: bytes
    # Fija «check_bytes».
    check_bytes: bytes = b""
    # Fija «expected_check_bytes».
    expected_check_bytes: bytes = b""
    # Fija «valid».
    valid: bool = True
    # Fija «error_reason».
    error_reason: str = ""

    @property
    # Define «type_name», que agrupa este paso para reutilizarlo dentro del módulo.
    def type_name(self) -> str:
        # Devuelve «get» a quien invocó esta función.
        return FRAME_TYPE_NAMES.get(self.frame_type, f"0x{self.frame_type:02X}")

    def to_bytes(self, detection: DetectionType) -> bytes:
        """Serializa la trama calculando el campo de detección de errores."""
        # Comprueba si len(self.payload) > 255.
        if len(self.payload) > 255:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ValueError("La carga útil de una trama no puede exceder 255 bytes.")
        # Fija «header» con el resultado de «bytes».
        header = bytes([START_DELIMITER, self.frame_type, self.seq_num & 0xFF, len(self.payload)])
        # Fija «protected».
        protected = bytes([self.frame_type, self.seq_num & 0xFF, len(self.payload)]) + self.payload
        # Fija «check» con el resultado de «compute_check_bytes».
        check = compute_check_bytes(protected, detection)
        # Fija «check_bytes».
        self.check_bytes = check
        # Fija «expected_check_bytes».
        self.expected_check_bytes = check
        # Devuelve el valor calculado a quien invocó esta función.
        return header + self.payload + check + bytes([END_DELIMITER])

    @classmethod
    def from_bytes(cls, raw: bytes, detection: DetectionType) -> "Frame":
        """
        Parsea una trama recibida y verifica su integridad con `detection`.
        Nunca lanza excepciones por tramas truncadas o corruptas: devuelve Frame(valid=False).
        """
        # Comprueba si len(raw) < 5.
        if len(raw) < 5:
            # Devuelve «cls» a quien invocó esta función.
            return cls(
                # Pasa el parámetro «frame_type» a esta operación.
                frame_type=0,
                # Pasa el parámetro «seq_num» a esta operación.
                seq_num=0,
                # Pasa los datos útiles de la trama a esta operación.
                payload=b"",
                # Pasa el parámetro «valid» a esta operación.
                valid=False,
                # Pasa el parámetro «error_reason» a esta operación.
                error_reason="Trama truncada (longitud insuficiente).",
            )
        # Comprueba si raw[0] != START_DELIMITER.
        if raw[0] != START_DELIMITER:
            # Devuelve «cls» a quien invocó esta función.
            return cls(
                # Pasa el parámetro «frame_type» a esta operación.
                frame_type=raw[1] if len(raw) > 1 else 0,
                # Pasa el parámetro «seq_num» a esta operación.
                seq_num=raw[2] if len(raw) > 2 else 0,
                # Pasa los datos útiles de la trama a esta operación.
                payload=b"",
                # Pasa el parámetro «valid» a esta operación.
                valid=False,
                # Pasa el parámetro «error_reason» a esta operación.
                error_reason=f"Delimitador de inicio inválido: 0x{raw[0]:02X}.",
            )

        # Fija «frame_type» con la parte indicada de «raw».
        frame_type = raw[1]
        # Fija «seq_num» con la parte indicada de «raw».
        seq_num = raw[2]
        # Fija «payload_len» con la parte indicada de «raw».
        payload_len = raw[3]
        # Fija «chk_len» con el resultado de «check_field_length».
        chk_len = check_field_length(3 + payload_len, detection)
        # Fija «expected_total».
        expected_total = 4 + payload_len + chk_len + 1

        # Comprueba si len(raw) < expected_total.
        if len(raw) < expected_total:
            # Devuelve «cls» a quien invocó esta función.
            return cls(
                # Pasa el parámetro «frame_type» a esta operación.
                frame_type=frame_type,
                # Pasa el parámetro «seq_num» a esta operación.
                seq_num=seq_num,
                # Pasa los datos útiles de la trama a esta operación.
                payload=raw[4 : 4 + payload_len],
                # Pasa el parámetro «valid» a esta operación.
                valid=False,
                # Pasa el parámetro «error_reason» a esta operación.
                error_reason=f"Trama incompleta: esperados {expected_total} bytes, recibidos {len(raw)}.",
            )

        # Fija los datos útiles de la trama con la parte indicada de «raw».
        payload = raw[4 : 4 + payload_len]
        # Fija «rx_check» con la parte indicada de «raw».
        rx_check = raw[4 + payload_len : 4 + payload_len + chk_len]
        # Fija «end_delim» con la parte indicada de «raw».
        end_delim = raw[4 + payload_len + chk_len]

        # Fija «protected».
        protected = bytes([frame_type, seq_num, payload_len]) + payload
        # Fija «is_ok, calc_check» con el resultado de «verify_check_bytes».
        is_ok, calc_check = verify_check_bytes(protected, rx_check, detection)

        # Fija «reason».
        reason = ""
        # Comprueba si end_delim != END_DELIMITER.
        if end_delim != END_DELIMITER:
            # Fija «is_ok».
            is_ok = False
            # Fija «reason».
            reason = f"Delimitador de fin inválido: 0x{end_delim:02X}."
        # Comprueba si not is_ok.
        elif not is_ok:
            # Fija «reason».
            reason = (
                f"Error de {detection.upper()}: recibido 0x{rx_check.hex()}, "
                f"calculado 0x{calc_check.hex()}."
            )

        # Devuelve «cls» a quien invocó esta función.
        return cls(
            # Pasa el parámetro «frame_type» a esta operación.
            frame_type=frame_type,
            # Pasa el parámetro «seq_num» a esta operación.
            seq_num=seq_num,
            # Pasa los datos útiles de la trama a esta operación.
            payload=payload,
            # Pasa el parámetro «check_bytes» a esta operación.
            check_bytes=rx_check,
            # Pasa el parámetro «expected_check_bytes» a esta operación.
            expected_check_bytes=calc_check,
            # Pasa el parámetro «valid» a esta operación.
            valid=is_ok,
            # Pasa el parámetro «error_reason» a esta operación.
            error_reason=reason,
        )


def expected_frame_byte_length(payload_len: int, detection: DetectionType) -> int:
    """Longitud total en bytes de una trama serializada."""
    # Fija «chk_len» con el resultado de «check_field_length».
    chk_len = check_field_length(3 + payload_len, detection)
    # Devuelve el valor calculado a quien invocó esta función.
    return 4 + payload_len + chk_len + 1
