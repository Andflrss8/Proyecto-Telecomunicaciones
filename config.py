"""
config.py — Configuración centralizada y validación de parámetros del sistema.

Relación con la materia de Telecomunicaciones:
Define los parámetros físicos (frecuencia de muestreo, portadoras FSK, teorema de
Nyquist, velocidad en baudios, amplitud), de enlace (sentido de transmisión, modo,
sincronización, detección y corrección de errores) y de perturbaciones del medio.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import List, Literal


class ConfigValidationError(ValueError):
    """Excepción legible para errores de validación en la configuración."""


RoleType = Literal["emisor", "receptor"]
DirectionType = Literal["simplex", "half_duplex", "full_duplex"]
ModeType = Literal["serie", "paralelo"]
SyncType = Literal["asincrona", "sincrona", "isocrona"]
DetectionType = Literal[
    "ninguna", "vrc_par", "vrc_impar", "lrc", "crc8", "crc16", "crc32"
]
CorrectionType = Literal[
    "ninguna",
    "stop_and_wait",
    "go_back_n",
    "selective_repeat",
    "hamming74",
    "hamming84",
    "hamming74_arq",
    "hamming84_arq",
]

# Bandas por defecto: ultrasónica (>18 kHz) y audible de respaldo (1-4 kHz)
ULTRASONIC_FREQ_0 = 18500.0
ULTRASONIC_FREQ_1 = 19500.0
ULTRASONIC_ACK_0 = 17000.0
ULTRASONIC_ACK_1 = 17500.0
ULTRASONIC_PARALLEL_FREQS = [
    15500.0,
    16000.0,
    16500.0,
    17000.0,
    17500.0,
    18000.0,
    18500.0,
    19000.0,
]

AUDIBLE_FREQ_0 = 1200.0
AUDIBLE_FREQ_1 = 2200.0
AUDIBLE_ACK_0 = 2800.0
AUDIBLE_ACK_1 = 3400.0
AUDIBLE_PARALLEL_FREQS = [
    1000.0,
    1300.0,
    1600.0,
    1900.0,
    2200.0,
    2500.0,
    2800.0,
    3100.0,
]


@dataclass
class PerturbationConfig:
    """Parámetros de perturbaciones inyectadas en el canal simulado."""

    enabled: bool = False
    snr_db: float = 25.0  # Relación señal a ruido gaussiano (dB)
    gaussian_noise: bool = False
    impulsive_noise_prob: float = 0.0  # Probabilidad por muestra de pico impulsivo
    impulsive_noise_amp: float = 0.8
    attenuation_db: float = 0.0  # Atenuación en dB (>= 0)
    clipping_threshold: float = 1.0  # < 1.0 produce distorsión por recorte
    echo_enabled: bool = False
    echo_delay_ms: float = 25.0
    echo_gain: float = 0.35
    clock_drift_ppm: float = 0.0  # Desfase de reloj en partes por millón
    frame_loss_prob: float = 0.0  # Pérdida artificial de tramas [0..1]
    bit_corruption_prob: float = 0.0  # BER artificial adicional [0..1]
    drop_next_ack: bool = False  # Escenario: perder el próximo ACK
    corrupt_next_crc: bool = False  # Escenario: romper CRC a propósito
    duplicate_next_frame: bool = False  # Escenario: duplicar trama
    reorder_next_frames: bool = False  # Escenario: tramas fuera de orden
    abort_mid_transmission: bool = False  # Escenario: cortar transmisión a la mitad


@dataclass
class TelecomConfig:
    """Configuración global del sistema de comunicación ultrasónica."""

    # --- Capa física ---
    sample_rate: int = 48000
    freq_0: float = ULTRASONIC_FREQ_0
    freq_1: float = ULTRASONIC_FREQ_1
    ack_freq_0: float = ULTRASONIC_ACK_0
    ack_freq_1: float = ULTRASONIC_ACK_1
    audible_mode: bool = False
    parallel_freqs: List[float] = field(
        default_factory=lambda: list(ULTRASONIC_PARALLEL_FREQS)
    )
    baud_rate: float = 50.0  # Símbolos por segundo (en serie = bps)
    amplitude: float = 0.6

    # --- Rol y parámetros de transmisión ---
    role: RoleType = "emisor"
    transmission_direction: DirectionType = "half_duplex"
    transmission_mode: ModeType = "serie"
    sync_mode: SyncType = "sincrona"
    isochronous_gap_symbols: int = 1  # Intervalo fijo entre bytes en modo isócrono

    # --- Control de errores ---
    error_detection: DetectionType = "crc16"
    error_correction: CorrectionType = "stop_and_wait"
    window_size: int = 4
    seq_bits: int = 4  # Espacio de secuencia: 2^seq_bits = 16
    frame_payload_size: int = 16  # Bytes máximos de carga útil por trama
    timeout_s: float = 2.5
    max_retries: int = 4

    # --- Perturbaciones ---
    perturbations: PerturbationConfig = field(default_factory=PerturbationConfig)

    def apply_band_preset(self, audible: bool) -> None:
        """Cambia entre banda ultrasónica (>18 kHz) y banda audible de respaldo."""
        self.audible_mode = audible
        if audible:
            self.freq_0 = AUDIBLE_FREQ_0
            self.freq_1 = AUDIBLE_FREQ_1
            self.ack_freq_0 = AUDIBLE_ACK_0
            self.ack_freq_1 = AUDIBLE_ACK_1
            self.parallel_freqs = list(AUDIBLE_PARALLEL_FREQS)
        else:
            self.freq_0 = ULTRASONIC_FREQ_0
            self.freq_1 = ULTRASONIC_FREQ_1
            self.ack_freq_0 = ULTRASONIC_ACK_0
            self.ack_freq_1 = ULTRASONIC_ACK_1
            self.parallel_freqs = list(ULTRASONIC_PARALLEL_FREQS)

    def validate(self) -> None:
        """
        Valida todos los parámetros físicos y de enlace.
        Lanza ConfigValidationError con un mensaje claro en español si algo es inválido.
        """
        if self.sample_rate < 8000 or self.sample_rate > 192000:
            raise ConfigValidationError(
                f"Frecuencia de muestreo fuera de rango ({self.sample_rate} Hz). "
                "Debe estar entre 8000 y 192000 Hz."
            )

        nyquist = self.sample_rate / 2.0
        for label, freq in [
            ("Frecuencia de 0", self.freq_0),
            ("Frecuencia de 1", self.freq_1),
            ("Frecuencia ACK 0", self.ack_freq_0),
            ("Frecuencia ACK 1", self.ack_freq_1),
        ]:
            if freq <= 0:
                raise ConfigValidationError(
                    f"{label} debe ser mayor que 0 Hz (recibido: {freq} Hz)."
                )
            if freq >= nyquist:
                raise ConfigValidationError(
                    f"{label} ({freq} Hz) viola el teorema de Nyquist "
                    f"(debe ser menor a {nyquist:.0f} Hz para fs={self.sample_rate} Hz)."
                )

        if abs(self.freq_0 - self.freq_1) < 50.0:
            raise ConfigValidationError(
                "Las frecuencias de 0 y 1 deben separarse al menos 50 Hz para poder demodularse."
            )

        if abs(self.ack_freq_0 - self.ack_freq_1) < 50.0:
            raise ConfigValidationError(
                "Las frecuencias de ACK 0 y ACK 1 deben separarse al menos 50 Hz."
            )

        if self.transmission_mode == "paralelo":
            if len(self.parallel_freqs) != 8:
                raise ConfigValidationError(
                    "El modo paralelo requiere exactamente 8 frecuencias portadoras (1 byte)."
                )
            for idx, pf in enumerate(self.parallel_freqs):
                if pf <= 0 or pf >= nyquist:
                    raise ConfigValidationError(
                        f"Portadora paralela #{idx} ({pf} Hz) fuera de rango (0 < f < {nyquist:.0f} Hz)."
                    )
            if len(set(round(f, 2) for f in self.parallel_freqs)) != 8:
                raise ConfigValidationError(
                    "Las 8 portadoras del modo paralelo deben ser distintas entre sí."
                )

        if self.baud_rate <= 0 or self.baud_rate > self.sample_rate / 4.0:
            raise ConfigValidationError(
                f"Velocidad en baudios inválida ({self.baud_rate}). "
                f"Debe ser > 0 y <= {self.sample_rate / 4.0:.0f}."
            )

        if self.amplitude <= 0.0 or self.amplitude > 1.0:
            raise ConfigValidationError(
                f"Amplitud fuera de rango ({self.amplitude}). Debe estar en (0, 1.0]."
            )

        if self.frame_payload_size < 1 or self.frame_payload_size > 255:
            raise ConfigValidationError(
                f"Tamaño de carga de trama inválido ({self.frame_payload_size}). Debe estar entre 1 y 255 bytes."
            )

        if self.seq_bits < 1 or self.seq_bits > 8:
            raise ConfigValidationError("Los bits de secuencia deben estar entre 1 y 8.")

        seq_space = 1 << self.seq_bits
        if self.window_size < 1:
            raise ConfigValidationError("El tamaño de ventana debe ser al menos 1.")
        if self.error_correction == "go_back_n" and self.window_size >= seq_space:
            raise ConfigValidationError(
                f"En Go-Back-N, la ventana ({self.window_size}) debe ser menor que "
                f"el espacio de secuencias ({seq_space})."
            )
        if self.error_correction == "selective_repeat" and self.window_size > (seq_space // 2):
            raise ConfigValidationError(
                f"En Rechazo Selectivo, la ventana ({self.window_size}) no puede exceder "
                f"la mitad del espacio de secuencias ({seq_space // 2})."
            )

        if self.timeout_s <= 0.05 or self.timeout_s > 60.0:
            raise ConfigValidationError(
                f"Timeout inválido ({self.timeout_s} s). Debe estar entre 0.05 y 60 s."
            )

        if self.max_retries < 0 or self.max_retries > 20:
            raise ConfigValidationError(
                f"Número máximo de reintentos inválido ({self.max_retries}). Debe estar entre 0 y 20."
            )

        p = self.perturbations
        if p.attenuation_db < 0:
            raise ConfigValidationError("La atenuación en dB no puede ser negativa.")
        if not (0.05 <= p.clipping_threshold <= 1.0):
            raise ConfigValidationError("El umbral de recorte debe estar entre 0.05 y 1.0.")
        for name, prob in [
            ("probabilidad de ruido impulsivo", p.impulsive_noise_prob),
            ("probabilidad de pérdida de tramas", p.frame_loss_prob),
            ("probabilidad de corrupción de bits", p.bit_corruption_prob),
        ]:
            if not (0.0 <= prob <= 1.0):
                raise ConfigValidationError(f"La {name} debe estar entre 0 y 1.")

    def to_dict(self) -> dict:
        """Serializa la configuración a un diccionario JSON-compatible."""
        return asdict(self)
