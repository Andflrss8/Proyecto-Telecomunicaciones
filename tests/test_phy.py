"""
tests/test_phy.py — Pruebas unitarias para la Capa Física (Etapa 1).

Verifica modulación/demodulación FSK serie y paralelo, Goertzel, FFT,
modos de sincronización (asíncrona, síncrona, isócrona), detección de preámbulo
y validación de parámetros.
"""

# Importa np.
import numpy as np
# Importa pytest.
import pytest

# Importa AUDIBLE_PARALLEL_FREQS, ConfigValidationError, PerturbationConfig, TelecomConfig desde config.
from config import (
    AUDIBLE_PARALLEL_FREQS,
    ConfigValidationError,
    PerturbationConfig,
    TelecomConfig,
)
# Importa SimulatedChannel desde phy.channel.
from phy.channel import SimulatedChannel
# Importa FSKDemodulator, FSKModulator, compute_fft, goertzel_power desde phy.fsk.
from phy.fsk import FSKDemodulator, FSKModulator, compute_fft, goertzel_power
# Importa DEFAULT_PREAMBLE_BITS, bits_to_bytes, bytes_to_bits, decode_sync_bits, encode_sync_bits, find_preamble_offset desde phy.sync.
from phy.sync import (
    DEFAULT_PREAMBLE_BITS,
    bits_to_bytes,
    bytes_to_bits,
    decode_sync_bits,
    encode_sync_bits,
    find_preamble_offset,
)


# Define «test_config_validation_rejects_nyquist_and_invalid_values», que verifica el resultado señalado en el nombre del caso.
def test_config_validation_rejects_nyquist_and_invalid_values():
    # Fija la configuración del enlace con el resultado de «TelecomConfig».
    cfg = TelecomConfig()
    # Comprueba la compatibilidad de los parámetros antes de usarlos.
    cfg.validate()

    # Fija «bad» con el resultado de «TelecomConfig».
    bad = TelecomConfig(sample_rate=44100, freq_1=23000.0)
    # Usa el recurso dentro del contexto que se ocupa de cerrarlo.
    with pytest.raises(ConfigValidationError, match="Nyquist"):
        # Comprueba la compatibilidad de los parámetros antes de usarlos.
        bad.validate()

    # Fija «bad_baud» con el resultado de «TelecomConfig».
    bad_baud = TelecomConfig(baud_rate=0)
    # Usa el recurso dentro del contexto que se ocupa de cerrarlo.
    with pytest.raises(ConfigValidationError):
        # Comprueba la compatibilidad de los parámetros antes de usarlos.
        bad_baud.validate()

    # Fija «bad_window» con el resultado de «TelecomConfig».
    bad_window = TelecomConfig(error_correction="go_back_n", seq_bits=3, window_size=8)
    # Usa el recurso dentro del contexto que se ocupa de cerrarlo.
    with pytest.raises(ConfigValidationError):
        # Comprueba la compatibilidad de los parámetros antes de usarlos.
        bad_window.validate()


# Define «test_fsk_serial_roundtrip_ultrasonic», que verifica el resultado señalado en el nombre del caso.
def test_fsk_serial_roundtrip_ultrasonic():
    # Fija «mod» con el resultado de «FSKModulator».
    mod = FSKModulator(sample_rate=48000, baud_rate=100.0, freq_0=18500.0, freq_1=19500.0)
    # Fija «demod» con el resultado de «FSKDemodulator».
    demod = FSKDemodulator(sample_rate=48000, baud_rate=100.0, freq_0=18500.0, freq_1=19500.0)

    # Fija la secuencia de ceros y unos.
    bits = [1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 0, 0, 1, 1]
    # Fija «audio» con el resultado de «modulate_serial».
    audio = mod.modulate_serial(bits)
    # Fija «recovered, metrics» con el resultado de «demodulate_serial».
    recovered, metrics = demod.demodulate_serial(audio, num_bits=len(bits))

    # Verifica el resultado esperado de este caso de prueba.
    assert recovered == bits
    # Verifica el resultado esperado de este caso de prueba.
    assert metrics["confidence"] > 0.7


# Define «test_fsk_parallel_roundtrip_audible», que verifica el resultado señalado en el nombre del caso.
def test_fsk_parallel_roundtrip_audible():
    # Fija «mod» con el resultado de «FSKModulator».
    mod = FSKModulator(
        # Pasa las muestras de audio por segundo a esta operación.
        sample_rate=48000,
        # Pasa el parámetro «baud_rate» a esta operación.
        baud_rate=50.0,
        # Pasa el parámetro «parallel_freqs» a esta operación.
        parallel_freqs=AUDIBLE_PARALLEL_FREQS,
    )
    # Fija «demod» con el resultado de «FSKDemodulator».
    demod = FSKDemodulator(
        # Pasa las muestras de audio por segundo a esta operación.
        sample_rate=48000,
        # Pasa el parámetro «baud_rate» a esta operación.
        baud_rate=50.0,
        # Pasa el parámetro «parallel_freqs» a esta operación.
        parallel_freqs=AUDIBLE_PARALLEL_FREQS,
    )

    # Fija los datos útiles de la trama.
    payload = b"Hola!"
    # Fija la secuencia de ceros y unos con el resultado de «bytes_to_bits».
    bits = bytes_to_bits(payload)
    # Fija «audio» con el resultado de «modulate_parallel».
    audio = mod.modulate_parallel(bits)
    # Fija «recovered, _» con el resultado de «demodulate_parallel».
    recovered, _ = demod.demodulate_parallel(audio, num_bytes=len(payload))

    # Verifica el resultado esperado de este caso de prueba.
    assert bits_to_bytes(recovered) == payload


@pytest.mark.parametrize("sync_mode", ["asincrona", "sincrona", "isocrona"])
# Define «test_sync_modes_roundtrip», que verifica el resultado señalado en el nombre del caso.
def test_sync_modes_roundtrip(sync_mode):
    # Fija los datos útiles de la trama con el resultado de «encode».
    payload = "Telecom 2026 🚀".encode("utf-8")
    # Fija la secuencia de ceros y unos con el resultado de «encode_sync_bits».
    bits = encode_sync_bits(payload, sync_mode, isochronous_gap_symbols=2)

    # Fija «mod» con el resultado de «FSKModulator».
    mod = FSKModulator(sample_rate=48000, baud_rate=100.0, freq_0=1200.0, freq_1=2200.0)
    # Fija «demod» con el resultado de «FSKDemodulator».
    demod = FSKDemodulator(sample_rate=48000, baud_rate=100.0, freq_0=1200.0, freq_1=2200.0)

    # Fija «audio» con el resultado de «modulate_serial».
    audio = mod.modulate_serial(bits)
    # Agregamos silencio inicial para probar detección de preámbulo
    silence = np.zeros(2400, dtype=np.float32)
    # Fija «rx_audio» con el resultado de «concatenate».
    rx_audio = np.concatenate([silence, audio])

    # Fija «offset, score» con el resultado de «find_preamble_offset».
    offset, score = find_preamble_offset(
        rx_audio, sample_rate=48000, baud_rate=100.0, freq_0=1200.0, freq_1=2200.0
    )
    # Verifica el resultado esperado de este caso de prueba.
    assert offset > 0
    # Verifica el resultado esperado de este caso de prueba.
    assert score > 0.6

    # Fija «data_bits_expected».
    data_bits_expected = len(bits) - len(DEFAULT_PREAMBLE_BITS)
    # Fija «rx_bits, _» con el resultado de «demodulate_serial».
    rx_bits, _ = demod.demodulate_serial(rx_audio[offset:], num_bits=data_bits_expected)
    # Fija «decoded, framing_errors» con el resultado de «decode_sync_bits».
    decoded, framing_errors = decode_sync_bits(rx_bits, sync_mode, isochronous_gap_symbols=2)

    # Verifica el resultado esperado de este caso de prueba.
    assert framing_errors == 0
    # Verifica el resultado esperado de este caso de prueba.
    assert decoded == payload


# Define «test_goertzel_and_fft_peak», que verifica el resultado señalado en el nombre del caso.
def test_goertzel_and_fft_peak():
    # Fija «fs».
    fs = 48000
    # Fija «t».
    t = np.arange(960) / fs
    # Fija «tone» con el resultado de «sin».
    tone = np.sin(2.0 * np.pi * 19000.0 * t)
    # Verifica el resultado esperado de este caso de prueba.
    assert goertzel_power(tone, 19000.0, fs) > goertzel_power(tone, 18000.0, fs) * 10
    # Fija «freqs, mag_db» con el resultado de «compute_fft».
    freqs, mag_db = compute_fft(tone, fs)
    # Fija «peak_freq» con la parte indicada de las frecuencias de análisis.
    peak_freq = freqs[int(np.argmax(mag_db))]
    # Verifica el resultado esperado de este caso de prueba.
    assert abs(peak_freq - 19000.0) < 100.0


# Define «test_simulated_channel_awgn_and_attenuation», que verifica el resultado señalado en el nombre del caso.
def test_simulated_channel_awgn_and_attenuation():
    # Fija «ch» con el resultado de «SimulatedChannel».
    ch = SimulatedChannel(sample_rate=48000, seed=42)
    # Fija «mod» con el resultado de «FSKModulator».
    mod = FSKModulator(sample_rate=48000, baud_rate=100.0, freq_0=18500.0, freq_1=19500.0)
    # Fija la secuencia de ceros y unos.
    bits = [0, 1, 0, 1, 1, 0, 1, 0]
    # Fija «audio» con el resultado de «modulate_serial».
    audio = mod.modulate_serial(bits)

    # Fija «perturb» con el resultado de «PerturbationConfig».
    perturb = PerturbationConfig(
        # Pasa el parámetro «enabled» a esta operación.
        enabled=True, gaussian_noise=True, snr_db=15.0, attenuation_db=6.0
    )
    # Fija la señal recibida con el resultado de «transmit».
    rx = ch.transmit(audio, perturb)
    # Verifica el resultado esperado de este caso de prueba.
    assert len(rx) == len(audio)
    # Verifica el resultado esperado de este caso de prueba.
    assert ch.last_stats["attenuation_measured_db"] > 4.0
    # Verifica el resultado esperado de este caso de prueba.
    assert 10.0 < ch.last_stats["snr_estimated_db"] < 20.0
