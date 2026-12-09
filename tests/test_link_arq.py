"""
tests/test_link_arq.py — Pruebas de Hamming y Protocolos ARQ (Etapa 3).

Cubre Hamming (7,4) y (8,4), Stop-and-Wait, Go-Back-N, Rechazo Selectivo,
modos Simplex/Half-Duplex/Full-Duplex, mensajes vacíos/largos/Unicode/emojis,
y escenarios de pérdida de ACK, corrupción de CRC y corte a la mitad.
"""

# Importa pytest.
import pytest

# Importa PerturbationConfig, TelecomConfig desde config.
from config import PerturbationConfig, TelecomConfig
# Importa ARQSession, ReceiverState, SenderState desde link.arq.
from link.arq import ARQSession, ReceiverState, SenderState
# Importa decode_bytes_hamming, decode_nibble_74, decode_nibble_84, encode_bytes_hamming, encode_nibble_74, encode_nibble_84 desde link.hamming.
from link.hamming import (
    decode_bytes_hamming,
    decode_nibble_74,
    decode_nibble_84,
    encode_bytes_hamming,
    encode_nibble_74,
    encode_nibble_84,
)


# Define «test_hamming_74_corrects_every_single_bit_position», que verifica el resultado señalado en el nombre del caso.
def test_hamming_74_corrects_every_single_bit_position():
    # Procesa cada «nibble» de «range».
    for nibble in range(16):
        # Fija «cw, _» con el resultado de «encode_nibble_74».
        cw, _ = encode_nibble_74(nibble)
        # Procesa cada «bit_pos» de «range».
        for bit_pos in range(7):
            # Fija «corrupted».
            corrupted = cw ^ (1 << bit_pos)
            # Fija «decoded, trace» con el resultado de «decode_nibble_74».
            decoded, trace = decode_nibble_74(corrupted)
            # Verifica el resultado esperado de este caso de prueba.
            assert decoded == nibble
            # Verifica el resultado esperado de este caso de prueba.
            assert trace["syndrome"] != 0


# Define «test_hamming_84_corrects_single_and_detects_double_errors», que verifica el resultado señalado en el nombre del caso.
def test_hamming_84_corrects_single_and_detects_double_errors():
    # Fija «cw, _» con el resultado de «encode_nibble_84».
    cw, _ = encode_nibble_84(0b1011)
    # 1 bit errado -> corrige
    dec1, t1 = decode_nibble_84(cw ^ (1 << 3))
    # Verifica el resultado esperado de este caso de prueba.
    assert dec1 == 0b1011
    # Verifica el resultado esperado de este caso de prueba.
    assert t1["double_error_detected"] is False

    # 2 bits errados -> detecta error doble sin corregir en falso
    _, t2 = decode_nibble_84(cw ^ (1 << 2) ^ (1 << 5))
    # Verifica el resultado esperado de este caso de prueba.
    assert t2["double_error_detected"] is True


# Define «test_hamming_bytes_roundtrip_with_errors», que verifica el resultado señalado en el nombre del caso.
def test_hamming_bytes_roundtrip_with_errors():
    # Fija «msg».
    msg = b"Hola"
    # Fija «enc, _» con el resultado de «encode_bytes_hamming».
    enc, _ = encode_bytes_hamming(msg, extended=True)
    # Corromper 1 bit en el primer nibble
    corrupted = bytearray(enc)
    # Actualiza «corrupted».
    corrupted[0] ^= 0x04
    # Fija «dec, summary» con el resultado de «decode_bytes_hamming».
    dec, summary = decode_bytes_hamming(bytes(corrupted), extended=True)
    # Verifica el resultado esperado de este caso de prueba.
    assert dec == msg
    # Verifica el resultado esperado de este caso de prueba.
    assert summary["corrected_bits"] == 1


@pytest.mark.parametrize("arq", ["stop_and_wait", "go_back_n", "selective_repeat"])
# Define «test_arq_protocols_recover_from_frame_loss_and_crc_corruption», que verifica el resultado señalado en el nombre del caso.
def test_arq_protocols_recover_from_frame_loss_and_crc_corruption(arq):
    # Fija la configuración del enlace con el resultado de «TelecomConfig».
    cfg = TelecomConfig(
        # Pasa el parámetro «audible_mode» a esta operación.
        audible_mode=True,
        # Pasa el parámetro «baud_rate» a esta operación.
        baud_rate=200.0,
        # Pasa el parámetro «frame_payload_size» a esta operación.
        frame_payload_size=8,
        # Pasa el parámetro «error_detection» a esta operación.
        error_detection="crc16",
        # Pasa el parámetro «error_correction» a esta operación.
        error_correction=arq,
        # Pasa la cantidad máxima de tramas pendientes a esta operación.
        window_size=3,
        # Pasa el parámetro «max_retries» a esta operación.
        max_retries=5,
        # Pasa el parámetro «perturbations» a esta operación.
        perturbations=PerturbationConfig(
            # Pasa el parámetro «enabled» a esta operación.
            enabled=True,
            # Pasa el parámetro «frame_loss_prob» a esta operación.
            frame_loss_prob=0.25,
        ),
    )
    # Ejecuta «apply_band_preset» en esta etapa.
    cfg.apply_band_preset(audible=True)
    # Fija «session» con el resultado de «ARQSession».
    session = ARQSession(cfg, rng_seed=7)
    # Fija «text».
    text = "Prueba ARQ con pérdida de tramas y acentos: áéíóú ñ 🚀"
    # Fija el informe de la simulación con el resultado de «run_simulated».
    res = session.run_simulated(text)

    # Verifica el resultado esperado de este caso de prueba.
    assert res.success is True
    # Verifica el resultado esperado de este caso de prueba.
    assert res.received_text == text
    # Verifica el resultado esperado de este caso de prueba.
    assert res.sender_state == SenderState.DONE.value
    # Verifica el resultado esperado de este caso de prueba.
    assert res.receiver_state == ReceiverState.COMPLETE.value


# Define «test_arq_recovers_from_lost_ack_and_broken_crc_scenarios», que verifica el resultado señalado en el nombre del caso.
def test_arq_recovers_from_lost_ack_and_broken_crc_scenarios():
    # Fija la configuración del enlace con el resultado de «TelecomConfig».
    cfg = TelecomConfig(
        # Pasa el parámetro «baud_rate» a esta operación.
        baud_rate=200.0,
        # Pasa el parámetro «frame_payload_size» a esta operación.
        frame_payload_size=10,
        # Pasa el parámetro «error_detection» a esta operación.
        error_detection="crc16",
        # Pasa el parámetro «error_correction» a esta operación.
        error_correction="stop_and_wait",
        # Pasa el parámetro «max_retries» a esta operación.
        max_retries=4,
        # Pasa el parámetro «perturbations» a esta operación.
        perturbations=PerturbationConfig(
            # Pasa el parámetro «enabled» a esta operación.
            enabled=True,
            # Pasa el parámetro «drop_next_ack» a esta operación.
            drop_next_ack=True,
            # Pasa el parámetro «corrupt_next_crc» a esta operación.
            corrupt_next_crc=True,
        ),
    )
    # Ejecuta «apply_band_preset» en esta etapa.
    cfg.apply_band_preset(audible=True)
    # Fija «session» con el resultado de «ARQSession».
    session = ARQSession(cfg, rng_seed=11)
    # Fija el informe de la simulación con el resultado de «run_simulated».
    res = session.run_simulated("Mensaje de prueba ACK+CRC")

    # Verifica el resultado esperado de este caso de prueba.
    assert res.success is True
    # Verifica el resultado esperado de este caso de prueba.
    assert res.metrics["retransmissions"] >= 2


# Define «test_simplex_and_full_duplex_and_hamming_arq», que verifica el resultado señalado en el nombre del caso.
def test_simplex_and_full_duplex_and_hamming_arq():
    # Procesa cada «direction, ec» de el valor calculado.
    for direction, ec in [
        ("simplex", "ninguna"),
        ("full_duplex", "go_back_n"),
        ("half_duplex", "hamming84_arq"),
    ]:
        # Fija la configuración del enlace con el resultado de «TelecomConfig».
        cfg = TelecomConfig(
            # Pasa el parámetro «transmission_direction» a esta operación.
            transmission_direction=direction,
            # Pasa el parámetro «error_correction» a esta operación.
            error_correction=ec,
            # Pasa el parámetro «baud_rate» a esta operación.
            baud_rate=200.0,
            # Pasa el parámetro «frame_payload_size» a esta operación.
            frame_payload_size=8,
            # Pasa la cantidad máxima de tramas pendientes a esta operación.
            window_size=2,
        )
        # Ejecuta «apply_band_preset» en esta etapa.
        cfg.apply_band_preset(audible=True)
        # Fija el informe de la simulación con el resultado de «run_simulated».
        res = ARQSession(cfg, rng_seed=1).run_simulated("Canal OK 123")
        # Verifica el resultado esperado de este caso de prueba.
        assert res.success is True
        # Verifica el resultado esperado de este caso de prueba.
        assert res.received_text == "Canal OK 123"


# Define «test_empty_message_and_abort_mid_transmission», que verifica el resultado señalado en el nombre del caso.
def test_empty_message_and_abort_mid_transmission():
    # Fija la configuración del enlace con el resultado de «TelecomConfig».
    cfg = TelecomConfig(baud_rate=200.0, frame_payload_size=4)
    # Ejecuta «apply_band_preset» en esta etapa.
    cfg.apply_band_preset(audible=True)
    # Fija «res_empty» con el resultado de «run_simulated».
    res_empty = ARQSession(cfg).run_simulated("")
    # Verifica el resultado esperado de este caso de prueba.
    assert res_empty.success is False
    # Verifica el resultado esperado de este caso de prueba.
    assert res_empty.sender_state == SenderState.ERROR.value

    # Fija «perturbations» con el resultado de «PerturbationConfig».
    cfg.perturbations = PerturbationConfig(enabled=True, abort_mid_transmission=True)
    # Fija «res_abort» con el resultado de «run_simulated».
    res_abort = ARQSession(cfg).run_simulated("Mensaje suficientemente largo para cortarse")
    # Verifica el resultado esperado de este caso de prueba.
    assert res_abort.success is False
    # Verifica el resultado esperado de este caso de prueba.
    assert res_abort.sender_state == SenderState.ERROR.value
