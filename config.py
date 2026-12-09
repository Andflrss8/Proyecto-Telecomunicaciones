"""
config.py — Configuración centralizada y validación de parámetros del sistema.

Relación con la materia de Telecomunicaciones:
Define los parámetros físicos (frecuencia de muestreo, portadoras FSK, teorema de
Nyquist, velocidad en baudios, amplitud), de enlace (sentido de transmisión, modo,
sincronización, detección y corrección de errores) y de perturbaciones del medio.
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa dataclass, field, asdict desde dataclasses.
from dataclasses import dataclass, field, asdict
# Importa List, Literal desde typing.
from typing import List, Literal


class ConfigValidationError(ValueError):
    """Excepción legible para errores de validación en la configuración."""


# Fija «RoleType» con la parte indicada de «Literal».
RoleType = Literal["emisor", "receptor"]
# Fija «DirectionType» con la parte indicada de «Literal».
DirectionType = Literal["simplex", "half_duplex", "full_duplex"]
# Fija «ModeType» con la parte indicada de «Literal».
ModeType = Literal["serie", "paralelo"]
# Fija «SyncType» con la parte indicada de «Literal».
SyncType = Literal["asincrona", "sincrona", "isocrona"]
# Fija «DetectionType» con la parte indicada de «Literal».
DetectionType = Literal[
    "ninguna", "vrc_par", "vrc_impar", "lrc", "crc8", "crc16", "crc32"
]
# Fija «CorrectionType» con la parte indicada de «Literal».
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
# Fija «ULTRASONIC_FREQ_1».
ULTRASONIC_FREQ_1 = 19500.0
# Fija «ULTRASONIC_ACK_0».
ULTRASONIC_ACK_0 = 17000.0
# Fija «ULTRASONIC_ACK_1».
ULTRASONIC_ACK_1 = 17500.0
# Fija «ULTRASONIC_PARALLEL_FREQS».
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

# Fija «AUDIBLE_FREQ_0».
AUDIBLE_FREQ_0 = 1200.0
# Fija «AUDIBLE_FREQ_1».
AUDIBLE_FREQ_1 = 2200.0
# Fija «AUDIBLE_ACK_0».
AUDIBLE_ACK_0 = 2800.0
# Fija «AUDIBLE_ACK_1».
AUDIBLE_ACK_1 = 3400.0
# Fija «AUDIBLE_PARALLEL_FREQS».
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

    # Fija «enabled».
    enabled: bool = False
    # Fija la relación señal a ruido.
    snr_db: float = 25.0  # Relación señal a ruido gaussiano (dB)
    gaussian_noise: bool = False
    # Fija «impulsive_noise_prob».
    impulsive_noise_prob: float = 0.0  # Probabilidad por muestra de pico impulsivo
    impulsive_noise_amp: float = 0.8
    # Fija «attenuation_db».
    attenuation_db: float = 0.0  # Atenuación en dB (>= 0)
    clipping_threshold: float = 1.0  # < 1.0 produce distorsión por recorte
    echo_enabled: bool = False
    # Fija «echo_delay_ms».
    echo_delay_ms: float = 25.0
    # Fija «echo_gain».
    echo_gain: float = 0.35
    # Fija «clock_drift_ppm».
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
    # Fija «freq_0».
    freq_0: float = ULTRASONIC_FREQ_0
    # Fija «freq_1».
    freq_1: float = ULTRASONIC_FREQ_1
    # Fija «ack_freq_0».
    ack_freq_0: float = ULTRASONIC_ACK_0
    # Fija «ack_freq_1».
    ack_freq_1: float = ULTRASONIC_ACK_1
    # Fija «audible_mode».
    audible_mode: bool = False
    # Fija «parallel_freqs» con el resultado de «field».
    parallel_freqs: List[float] = field(
        # Pasa el parámetro «default_factory» a esta operación.
        default_factory=lambda: list(ULTRASONIC_PARALLEL_FREQS)
    )
    # Fija «baud_rate».
    baud_rate: float = 50.0  # Símbolos por segundo (en serie = bps)
    amplitude: float = 0.6

    # --- Rol y parámetros de transmisión ---
    role: RoleType = "emisor"
    # Fija «transmission_direction».
    transmission_direction: DirectionType = "half_duplex"
    # Fija «transmission_mode».
    transmission_mode: ModeType = "serie"
    # Fija «sync_mode».
    sync_mode: SyncType = "sincrona"
    # Fija «isochronous_gap_symbols».
    isochronous_gap_symbols: int = 1  # Intervalo fijo entre bytes en modo isócrono

    # --- Control de errores ---
    error_detection: DetectionType = "crc16"
    # Fija «error_correction».
    error_correction: CorrectionType = "stop_and_wait"
    # Fija la cantidad máxima de tramas pendientes.
    window_size: int = 4
    # Fija «seq_bits».
    seq_bits: int = 4  # Espacio de secuencia: 2^seq_bits = 16
    frame_payload_size: int = 16  # Bytes máximos de carga útil por trama
    timeout_s: float = 2.5
    # Fija «max_retries».
    max_retries: int = 4

    # --- Perturbaciones ---
    perturbations: PerturbationConfig = field(default_factory=PerturbationConfig)

    def apply_band_preset(self, audible: bool) -> None:
        """Cambia entre banda ultrasónica (>18 kHz) y banda audible de respaldo."""
        # Fija «audible_mode».
        self.audible_mode = audible
        # Comprueba si audible.
        if audible:
            # Fija «freq_0».
            self.freq_0 = AUDIBLE_FREQ_0
            # Fija «freq_1».
            self.freq_1 = AUDIBLE_FREQ_1
            # Fija «ack_freq_0».
            self.ack_freq_0 = AUDIBLE_ACK_0
            # Fija «ack_freq_1».
            self.ack_freq_1 = AUDIBLE_ACK_1
            # Fija «parallel_freqs» con el resultado de «list».
            self.parallel_freqs = list(AUDIBLE_PARALLEL_FREQS)
        else:
            # Fija «freq_0».
            self.freq_0 = ULTRASONIC_FREQ_0
            # Fija «freq_1».
            self.freq_1 = ULTRASONIC_FREQ_1
            # Fija «ack_freq_0».
            self.ack_freq_0 = ULTRASONIC_ACK_0
            # Fija «ack_freq_1».
            self.ack_freq_1 = ULTRASONIC_ACK_1
            # Fija «parallel_freqs» con el resultado de «list».
            self.parallel_freqs = list(ULTRASONIC_PARALLEL_FREQS)

    # Verifica que la configuración pueda usarse antes de transmitir.
    def validate(self) -> None:
        """
        Valida todos los parámetros físicos y de enlace.
        Lanza ConfigValidationError con un mensaje claro en español si algo es inválido.
        """
        # Comprueba si self.sample_rate < 8000 or self.sample_rate > 192000.
        if self.sample_rate < 8000 or self.sample_rate > 192000:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError(
                f"Frecuencia de muestreo fuera de rango ({self.sample_rate} Hz). "
                "Debe estar entre 8000 y 192000 Hz."
            )

        # Fija «nyquist».
        nyquist = self.sample_rate / 2.0
        # Procesa cada «label, freq» de «freq_0, freq_1, ack_freq_0, ack_freq_1».
        for label, freq in [
            ("Frecuencia de 0", self.freq_0),
            ("Frecuencia de 1", self.freq_1),
            ("Frecuencia ACK 0", self.ack_freq_0),
            ("Frecuencia ACK 1", self.ack_freq_1),
        ]:
            # Comprueba si freq <= 0.
            if freq <= 0:
                # Detiene este flujo y comunica la causa del error al llamador.
                raise ConfigValidationError(
                    f"{label} debe ser mayor que 0 Hz (recibido: {freq} Hz)."
                )
            # Comprueba si freq >= nyquist.
            if freq >= nyquist:
                # Detiene este flujo y comunica la causa del error al llamador.
                raise ConfigValidationError(
                    f"{label} ({freq} Hz) viola el teorema de Nyquist "
                    f"(debe ser menor a {nyquist:.0f} Hz para fs={self.sample_rate} Hz)."
                )

        # Comprueba si abs(self.freq_0 - self.freq_1) < 50.0.
        if abs(self.freq_0 - self.freq_1) < 50.0:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError(
                "Las frecuencias de 0 y 1 deben separarse al menos 50 Hz para poder demodularse."
            )

        # Comprueba si abs(self.ack_freq_0 - self.ack_freq_1) < 50.0.
        if abs(self.ack_freq_0 - self.ack_freq_1) < 50.0:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError(
                "Las frecuencias de ACK 0 y ACK 1 deben separarse al menos 50 Hz."
            )

        # Comprueba si self.transmission_mode == 'paralelo'.
        if self.transmission_mode == "paralelo":
            # Comprueba si len(self.parallel_freqs) != 8.
            if len(self.parallel_freqs) != 8:
                # Detiene este flujo y comunica la causa del error al llamador.
                raise ConfigValidationError(
                    "El modo paralelo requiere exactamente 8 frecuencias portadoras (1 byte)."
                )
            # Procesa cada «idx, pf» de «enumerate».
            for idx, pf in enumerate(self.parallel_freqs):
                # Comprueba si pf <= 0 or pf >= nyquist.
                if pf <= 0 or pf >= nyquist:
                    # Detiene este flujo y comunica la causa del error al llamador.
                    raise ConfigValidationError(
                        f"Portadora paralela #{idx} ({pf} Hz) fuera de rango (0 < f < {nyquist:.0f} Hz)."
                    )
            # Comprueba si len(set((round(f, 2) for f in self.parallel_freqs))) != 8.
            if len(set(round(f, 2) for f in self.parallel_freqs)) != 8:
                # Detiene este flujo y comunica la causa del error al llamador.
                raise ConfigValidationError(
                    "Las 8 portadoras del modo paralelo deben ser distintas entre sí."
                )

        # Comprueba si self.baud_rate <= 0 or self.baud_rate > self.sample_rate / 4.0.
        if self.baud_rate <= 0 or self.baud_rate > self.sample_rate / 4.0:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError(
                f"Velocidad en baudios inválida ({self.baud_rate}). "
                f"Debe ser > 0 y <= {self.sample_rate / 4.0:.0f}."
            )

        # Comprueba si self.amplitude <= 0.0 or self.amplitude > 1.0.
        if self.amplitude <= 0.0 or self.amplitude > 1.0:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError(
                f"Amplitud fuera de rango ({self.amplitude}). Debe estar en (0, 1.0]."
            )

        # Comprueba si self.frame_payload_size < 1 or self.frame_payload_size > 255.
        if self.frame_payload_size < 1 or self.frame_payload_size > 255:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError(
                f"Tamaño de carga de trama inválido ({self.frame_payload_size}). Debe estar entre 1 y 255 bytes."
            )

        # Comprueba si self.seq_bits < 1 or self.seq_bits > 8.
        if self.seq_bits < 1 or self.seq_bits > 8:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError("Los bits de secuencia deben estar entre 1 y 8.")

        # Fija «seq_space».
        seq_space = 1 << self.seq_bits
        # Comprueba si self.window_size < 1.
        if self.window_size < 1:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError("El tamaño de ventana debe ser al menos 1.")
        # Comprueba si self.error_correction == 'go_back_n' and self.window_size >= seq_space.
        if self.error_correction == "go_back_n" and self.window_size >= seq_space:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError(
                f"En Go-Back-N, la ventana ({self.window_size}) debe ser menor que "
                f"el espacio de secuencias ({seq_space})."
            )
        # Comprueba si self.error_correction == 'selective_repeat' and self.window_size > seq_space // 2.
        if self.error_correction == "selective_repeat" and self.window_size > (seq_space // 2):
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError(
                f"En Rechazo Selectivo, la ventana ({self.window_size}) no puede exceder "
                f"la mitad del espacio de secuencias ({seq_space // 2})."
            )

        # Comprueba si self.timeout_s <= 0.05 or self.timeout_s > 60.0.
        if self.timeout_s <= 0.05 or self.timeout_s > 60.0:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError(
                f"Timeout inválido ({self.timeout_s} s). Debe estar entre 0.05 y 60 s."
            )

        # Comprueba si self.max_retries < 0 or self.max_retries > 20.
        if self.max_retries < 0 or self.max_retries > 20:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError(
                f"Número máximo de reintentos inválido ({self.max_retries}). Debe estar entre 0 y 20."
            )

        # Fija «p».
        p = self.perturbations
        # Comprueba si p.attenuation_db < 0.
        if p.attenuation_db < 0:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError("La atenuación en dB no puede ser negativa.")
        # Comprueba si not 0.05 <= p.clipping_threshold <= 1.0.
        if not (0.05 <= p.clipping_threshold <= 1.0):
            # Detiene este flujo y comunica la causa del error al llamador.
            raise ConfigValidationError("El umbral de recorte debe estar entre 0.05 y 1.0.")
        # Procesa cada «name, prob» de «impulsive_noise_prob, frame_loss_prob, bit_corruption_prob».
        for name, prob in [
            ("probabilidad de ruido impulsivo", p.impulsive_noise_prob),
            ("probabilidad de pérdida de tramas", p.frame_loss_prob),
            ("probabilidad de corrupción de bits", p.bit_corruption_prob),
        ]:
            # Comprueba si not 0.0 <= prob <= 1.0.
            if not (0.0 <= prob <= 1.0):
                # Detiene este flujo y comunica la causa del error al llamador.
                raise ConfigValidationError(f"La {name} debe estar entre 0 y 1.")

    def to_dict(self) -> dict:
        """Serializa la configuración a un diccionario JSON-compatible."""
        # Devuelve «asdict» a quien invocó esta función.
        return asdict(self)
