"""
tests/test_link_arq.py — Pruebas de Hamming y Protocolos ARQ (Etapa 3).

Cubre Hamming (7,4) y (8,4), Stop-and-Wait, Go-Back-N, Rechazo Selectivo,
modos Simplex/Half-Duplex/Full-Duplex, mensajes vacíos/largos/Unicode/emojis,
y escenarios de pérdida de ACK, corrupción de CRC y corte a la mitad.
"""

import pytest

from config import PerturbationConfig, TelecomConfig
from link.arq import ARQSession, ReceiverState, SenderState
from link.hamming import (
    decode_bytes_hamming,
    decode_nibble_74,
    decode_nibble_84,
    encode_bytes_hamming,
    encode_nibble_74,
    encode_nibble_84,
)


def test_hamming_74_corrects_every_single_bit_position():
    for nibble in range(16):
        cw, _ = encode_nibble_74(nibble)
        for bit_pos in range(7):
            corrupted = cw ^ (1 << bit_pos)
            decoded, trace = decode_nibble_74(corrupted)
            assert decoded == nibble
            assert trace["syndrome"] != 0


def test_hamming_84_corrects_single_and_detects_double_errors():
    cw, _ = encode_nibble_84(0b1011)
    # 1 bit errado -> corrige
    dec1, t1 = decode_nibble_84(cw ^ (1 << 3))
    assert dec1 == 0b1011
    assert t1["double_error_detected"] is False

    # 2 bits errados -> detecta error doble sin corregir en falso
    _, t2 = decode_nibble_84(cw ^ (1 << 2) ^ (1 << 5))
    assert t2["double_error_detected"] is True


def test_hamming_bytes_roundtrip_with_errors():
    msg = b"Hola"
    enc, _ = encode_bytes_hamming(msg, extended=True)
    # Corromper 1 bit en el primer nibble
    corrupted = bytearray(enc)
    corrupted[0] ^= 0x04
    dec, summary = decode_bytes_hamming(bytes(corrupted), extended=True)
    assert dec == msg
    assert summary["corrected_bits"] == 1


@pytest.mark.parametrize("arq", ["stop_and_wait", "go_back_n", "selective_repeat"])
def test_arq_protocols_recover_from_frame_loss_and_crc_corruption(arq):
    cfg = TelecomConfig(
        audible_mode=True,
        baud_rate=200.0,
        frame_payload_size=8,
        error_detection="crc16",
        error_correction=arq,
        window_size=3,
        max_retries=5,
        perturbations=PerturbationConfig(
            enabled=True,
            frame_loss_prob=0.25,
        ),
    )
    cfg.apply_band_preset(audible=True)
    session = ARQSession(cfg, rng_seed=7)
    text = "Prueba ARQ con pérdida de tramas y acentos: áéíóú ñ 🚀"
    res = session.run_simulated(text)

    assert res.success is True
    assert res.received_text == text
    assert res.sender_state == SenderState.DONE.value
    assert res.receiver_state == ReceiverState.COMPLETE.value


def test_arq_recovers_from_lost_ack_and_broken_crc_scenarios():
    cfg = TelecomConfig(
        baud_rate=200.0,
        frame_payload_size=10,
        error_detection="crc16",
        error_correction="stop_and_wait",
        max_retries=4,
        perturbations=PerturbationConfig(
            enabled=True,
            drop_next_ack=True,
            corrupt_next_crc=True,
        ),
    )
    cfg.apply_band_preset(audible=True)
    session = ARQSession(cfg, rng_seed=11)
    res = session.run_simulated("Mensaje de prueba ACK+CRC")

    assert res.success is True
    assert res.metrics["retransmissions"] >= 2


def test_simplex_and_full_duplex_and_hamming_arq():
    for direction, ec in [
        ("simplex", "ninguna"),
        ("full_duplex", "go_back_n"),
        ("half_duplex", "hamming84_arq"),
    ]:
        cfg = TelecomConfig(
            transmission_direction=direction,
            error_correction=ec,
            baud_rate=200.0,
            frame_payload_size=8,
            window_size=2,
        )
        cfg.apply_band_preset(audible=True)
        res = ARQSession(cfg, rng_seed=1).run_simulated("Canal OK 123")
        assert res.success is True
        assert res.received_text == "Canal OK 123"


def test_empty_message_and_abort_mid_transmission():
    cfg = TelecomConfig(baud_rate=200.0, frame_payload_size=4)
    cfg.apply_band_preset(audible=True)
    res_empty = ARQSession(cfg).run_simulated("")
    assert res_empty.success is False
    assert res_empty.sender_state == SenderState.ERROR.value

    cfg.perturbations = PerturbationConfig(enabled=True, abort_mid_transmission=True)
    res_abort = ARQSession(cfg).run_simulated("Mensaje suficientemente largo para cortarse")
    assert res_abort.success is False
    assert res_abort.sender_state == SenderState.ERROR.value
