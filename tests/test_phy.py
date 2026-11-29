"""
tests/test_phy.py — Pruebas unitarias para la Capa Física (Etapa 1).

Verifica modulación/demodulación FSK serie y paralelo, Goertzel, FFT,
modos de sincronización (asíncrona, síncrona, isócrona), detección de preámbulo
y validación de parámetros.
"""

import numpy as np
import pytest

from config import (
    AUDIBLE_PARALLEL_FREQS,
    ConfigValidationError,
    PerturbationConfig,
    TelecomConfig,
)
from phy.channel import SimulatedChannel
from phy.fsk import FSKDemodulator, FSKModulator, compute_fft, goertzel_power
from phy.sync import (
    DEFAULT_PREAMBLE_BITS,
    bits_to_bytes,
    bytes_to_bits,
    decode_sync_bits,
    encode_sync_bits,
    find_preamble_offset,
)


def test_config_validation_rejects_nyquist_and_invalid_values():
    cfg = TelecomConfig()
    cfg.validate()

    bad = TelecomConfig(sample_rate=44100, freq_1=23000.0)
    with pytest.raises(ConfigValidationError, match="Nyquist"):
        bad.validate()

    bad_baud = TelecomConfig(baud_rate=0)
    with pytest.raises(ConfigValidationError):
        bad_baud.validate()

    bad_window = TelecomConfig(error_correction="go_back_n", seq_bits=3, window_size=8)
    with pytest.raises(ConfigValidationError):
        bad_window.validate()


def test_fsk_serial_roundtrip_ultrasonic():
    mod = FSKModulator(sample_rate=48000, baud_rate=100.0, freq_0=18500.0, freq_1=19500.0)
    demod = FSKDemodulator(sample_rate=48000, baud_rate=100.0, freq_0=18500.0, freq_1=19500.0)

    bits = [1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 0, 0, 1, 1]
    audio = mod.modulate_serial(bits)
    recovered, metrics = demod.demodulate_serial(audio, num_bits=len(bits))

    assert recovered == bits
    assert metrics["confidence"] > 0.7


def test_fsk_parallel_roundtrip_audible():
    mod = FSKModulator(
        sample_rate=48000,
        baud_rate=50.0,
        parallel_freqs=AUDIBLE_PARALLEL_FREQS,
    )
    demod = FSKDemodulator(
        sample_rate=48000,
        baud_rate=50.0,
        parallel_freqs=AUDIBLE_PARALLEL_FREQS,
    )

    payload = b"Hola!"
    bits = bytes_to_bits(payload)
    audio = mod.modulate_parallel(bits)
    recovered, _ = demod.demodulate_parallel(audio, num_bytes=len(payload))

    assert bits_to_bytes(recovered) == payload


@pytest.mark.parametrize("sync_mode", ["asincrona", "sincrona", "isocrona"])
def test_sync_modes_roundtrip(sync_mode):
    payload = "Telecom 2026 🚀".encode("utf-8")
    bits = encode_sync_bits(payload, sync_mode, isochronous_gap_symbols=2)

    mod = FSKModulator(sample_rate=48000, baud_rate=100.0, freq_0=1200.0, freq_1=2200.0)
    demod = FSKDemodulator(sample_rate=48000, baud_rate=100.0, freq_0=1200.0, freq_1=2200.0)

    audio = mod.modulate_serial(bits)
    # Agregamos silencio inicial para probar detección de preámbulo
    silence = np.zeros(2400, dtype=np.float32)
    rx_audio = np.concatenate([silence, audio])

    offset, score = find_preamble_offset(
        rx_audio, sample_rate=48000, baud_rate=100.0, freq_0=1200.0, freq_1=2200.0
    )
    assert offset > 0
    assert score > 0.6

    data_bits_expected = len(bits) - len(DEFAULT_PREAMBLE_BITS)
    rx_bits, _ = demod.demodulate_serial(rx_audio[offset:], num_bits=data_bits_expected)
    decoded, framing_errors = decode_sync_bits(rx_bits, sync_mode, isochronous_gap_symbols=2)

    assert framing_errors == 0
    assert decoded == payload


def test_goertzel_and_fft_peak():
    fs = 48000
    t = np.arange(960) / fs
    tone = np.sin(2.0 * np.pi * 19000.0 * t)
    assert goertzel_power(tone, 19000.0, fs) > goertzel_power(tone, 18000.0, fs) * 10
    freqs, mag_db = compute_fft(tone, fs)
    peak_freq = freqs[int(np.argmax(mag_db))]
    assert abs(peak_freq - 19000.0) < 100.0


def test_simulated_channel_awgn_and_attenuation():
    ch = SimulatedChannel(sample_rate=48000, seed=42)
    mod = FSKModulator(sample_rate=48000, baud_rate=100.0, freq_0=18500.0, freq_1=19500.0)
    bits = [0, 1, 0, 1, 1, 0, 1, 0]
    audio = mod.modulate_serial(bits)

    perturb = PerturbationConfig(
        enabled=True, gaussian_noise=True, snr_db=15.0, attenuation_db=6.0
    )
    rx = ch.transmit(audio, perturb)
    assert len(rx) == len(audio)
    assert ch.last_stats["attenuation_measured_db"] > 4.0
    assert 10.0 < ch.last_stats["snr_estimated_db"] < 20.0
