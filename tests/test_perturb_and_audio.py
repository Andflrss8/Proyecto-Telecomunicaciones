"""
tests/test_perturb_and_audio.py — Pruebas de perturbaciones, calibración y backends (Etapas 4 y 5).
"""

import numpy as np

from audio.simulated import SimulatedAudioBackend
from audio.sounddevice_backend import SoundDeviceBackend
from config import PerturbationConfig
from phy.calibration import (
    analyze_calibration_response,
    generate_calibration_sweep,
    run_ber_vs_snr_sweep,
)
from phy.channel import SimulatedChannel
from phy.fsk import FSKModulator


def test_all_perturbations_apply_cleanly():
    ch = SimulatedChannel(sample_rate=48000, seed=99)
    mod = FSKModulator(sample_rate=48000, baud_rate=100.0, freq_0=1200.0, freq_1=2200.0)
    sig = mod.modulate_serial([1, 0, 1, 0, 1, 1, 0, 0])

    perturb = PerturbationConfig(
        enabled=True,
        gaussian_noise=True,
        snr_db=12.0,
        impulsive_noise_prob=0.01,
        attenuation_db=3.0,
        clipping_threshold=0.4,
        echo_enabled=True,
        echo_delay_ms=10.0,
        echo_gain=0.3,
        clock_drift_ppm=500.0,
    )
    out = ch.transmit(sig, perturb)
    assert len(out) == len(sig)
    assert np.max(np.abs(out)) <= 1.0


def test_calibration_sweep_detects_ultrasonic_or_audible():
    sweep, freqs, n_tone = generate_calibration_sweep(sample_rate=48000)
    assert len(sweep) > 0
    # Canal ideal -> debe recomendar ultrasonido
    res_ideal = analyze_calibration_response(sweep, freqs, n_tone, sample_rate=48000)
    assert res_ideal["recommended_band"] == "ultrasonido"

    # Simulamos un celular que recorta por completo > 16 kHz
    t = np.arange(len(sweep)) / 48000.0
    # Atenuamos frecuencias altas multiplicando la parte final del barrido
    cut_idx = sum(1 for f in freqs if f < 16000.0) * n_tone
    filtered = sweep.copy()
    filtered[cut_idx:] *= 0.001
    res_phone = analyze_calibration_response(filtered, freqs, n_tone, sample_rate=48000)
    assert res_phone["recommended_band"] == "audible"


def test_ber_vs_snr_sweep_generates_series():
    data = run_ber_vs_snr_sweep([5.0, 20.0])
    assert len(data["series"]) == 3
    for pts in data["series"].values():
        assert len(pts) == 2


def test_simulated_and_sounddevice_backends():
    sim = SimulatedAudioBackend(sample_rate=48000)
    assert sim.is_available() is True
    tone = np.sin(2 * np.pi * 1000 * np.arange(480) / 48000).astype(np.float32)
    rec = sim.play_and_record(tone, 48000, extra_listen_s=0.05)
    assert len(rec) > len(tone)

    sd_backend = SoundDeviceBackend()
    # No debe lanzar excepción al consultar disponibilidad
    _ = isinstance(sd_backend.is_available(), bool)
