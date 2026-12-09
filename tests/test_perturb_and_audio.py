"""
tests/test_perturb_and_audio.py — Pruebas de perturbaciones, calibración y backends (Etapas 4 y 5).
"""

# Importa np.
import numpy as np

# Importa SimulatedAudioBackend desde audio.simulated.
from audio.simulated import SimulatedAudioBackend
# Importa SoundDeviceBackend desde audio.sounddevice_backend.
from audio.sounddevice_backend import SoundDeviceBackend
# Importa PerturbationConfig desde config.
from config import PerturbationConfig
# Importa analyze_calibration_response, generate_calibration_sweep, run_ber_vs_snr_sweep desde phy.calibration.
from phy.calibration import (
    analyze_calibration_response,
    generate_calibration_sweep,
    run_ber_vs_snr_sweep,
)
# Importa SimulatedChannel desde phy.channel.
from phy.channel import SimulatedChannel
# Importa FSKModulator desde phy.fsk.
from phy.fsk import FSKModulator


# Define «test_all_perturbations_apply_cleanly», que verifica el resultado señalado en el nombre del caso.
def test_all_perturbations_apply_cleanly():
    # Fija «ch» con el resultado de «SimulatedChannel».
    ch = SimulatedChannel(sample_rate=48000, seed=99)
    # Fija «mod» con el resultado de «FSKModulator».
    mod = FSKModulator(sample_rate=48000, baud_rate=100.0, freq_0=1200.0, freq_1=2200.0)
    # Fija «sig» con el resultado de «modulate_serial».
    sig = mod.modulate_serial([1, 0, 1, 0, 1, 1, 0, 0])

    # Fija «perturb» con el resultado de «PerturbationConfig».
    perturb = PerturbationConfig(
        # Pasa el parámetro «enabled» a esta operación.
        enabled=True,
        # Pasa el parámetro «gaussian_noise» a esta operación.
        gaussian_noise=True,
        # Pasa la relación señal a ruido a esta operación.
        snr_db=12.0,
        # Pasa el parámetro «impulsive_noise_prob» a esta operación.
        impulsive_noise_prob=0.01,
        # Pasa el parámetro «attenuation_db» a esta operación.
        attenuation_db=3.0,
        # Pasa el parámetro «clipping_threshold» a esta operación.
        clipping_threshold=0.4,
        # Pasa el parámetro «echo_enabled» a esta operación.
        echo_enabled=True,
        # Pasa el parámetro «echo_delay_ms» a esta operación.
        echo_delay_ms=10.0,
        # Pasa el parámetro «echo_gain» a esta operación.
        echo_gain=0.3,
        # Pasa el parámetro «clock_drift_ppm» a esta operación.
        clock_drift_ppm=500.0,
    )
    # Fija la salida acumulada con el resultado de «transmit».
    out = ch.transmit(sig, perturb)
    # Verifica el resultado esperado de este caso de prueba.
    assert len(out) == len(sig)
    # Verifica el resultado esperado de este caso de prueba.
    assert np.max(np.abs(out)) <= 1.0


# Define «test_calibration_sweep_detects_ultrasonic_or_audible», que verifica el resultado señalado en el nombre del caso.
def test_calibration_sweep_detects_ultrasonic_or_audible():
    # Fija «sweep, freqs, n_tone» con el resultado de «generate_calibration_sweep».
    sweep, freqs, n_tone = generate_calibration_sweep(sample_rate=48000)
    # Verifica el resultado esperado de este caso de prueba.
    assert len(sweep) > 0
    # Canal ideal -> debe recomendar ultrasonido
    res_ideal = analyze_calibration_response(sweep, freqs, n_tone, sample_rate=48000)
    # Verifica el resultado esperado de este caso de prueba.
    assert res_ideal["recommended_band"] == "ultrasonido"

    # Simulamos un celular que recorta por completo > 16 kHz
    t = np.arange(len(sweep)) / 48000.0
    # Atenuamos frecuencias altas multiplicando la parte final del barrido
    cut_idx = sum(1 for f in freqs if f < 16000.0) * n_tone
    # Fija «filtered» con el resultado de «copy».
    filtered = sweep.copy()
    # Actualiza «filtered».
    filtered[cut_idx:] *= 0.001
    # Fija «res_phone» con el resultado de «analyze_calibration_response».
    res_phone = analyze_calibration_response(filtered, freqs, n_tone, sample_rate=48000)
    # Verifica el resultado esperado de este caso de prueba.
    assert res_phone["recommended_band"] == "audible"


# Define «test_ber_vs_snr_sweep_generates_series», que verifica el resultado señalado en el nombre del caso.
def test_ber_vs_snr_sweep_generates_series():
    # Fija los datos del paso actual con el resultado de «run_ber_vs_snr_sweep».
    data = run_ber_vs_snr_sweep([5.0, 20.0])
    # Verifica el resultado esperado de este caso de prueba.
    assert len(data["series"]) == 3
    # Procesa cada «pts» de «values».
    for pts in data["series"].values():
        # Verifica el resultado esperado de este caso de prueba.
        assert len(pts) == 2


# Define «test_simulated_and_sounddevice_backends», que verifica el resultado señalado en el nombre del caso.
def test_simulated_and_sounddevice_backends():
    # Fija «sim» con el resultado de «SimulatedAudioBackend».
    sim = SimulatedAudioBackend(sample_rate=48000)
    # Verifica el resultado esperado de este caso de prueba.
    assert sim.is_available() is True
    # Fija «tone» con el resultado de «astype».
    tone = np.sin(2 * np.pi * 1000 * np.arange(480) / 48000).astype(np.float32)
    # Fija «rec» con el resultado de «play_and_record».
    rec = sim.play_and_record(tone, 48000, extra_listen_s=0.05)
    # Verifica el resultado esperado de este caso de prueba.
    assert len(rec) > len(tone)

    # Fija «sd_backend» con el resultado de «SoundDeviceBackend».
    sd_backend = SoundDeviceBackend()
    # No debe lanzar excepción al consultar disponibilidad
    _ = isinstance(sd_backend.is_available(), bool)
