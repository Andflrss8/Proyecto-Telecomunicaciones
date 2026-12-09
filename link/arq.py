"""
link/arq.py — Protocolos ARQ (Stop-and-Wait, Go-Back-N, Rechazo Selectivo) y Máquinas de Estado.

Relación con Telecomunicaciones:
- Sentidos de transmisión:
  * Simplex (SPX): flujo unidireccional sin canal de retorno ni ACK.
  * Half-Duplex (HDX): canal compartido por turnos; Emisor envía trama, Receptor
    devuelve ACK/NAK, y ambos pueden intercambiar rol al finalizar el mensaje.
  * Full-Duplex (FDX): transmisión simultánea usando dos bandas separadas
    (banda de datos y banda de ACK/NAK).
- Control de errores ARQ:
  * Stop-and-Wait: ventana = 1, espera confirmación tras cada trama.
  * Go-Back-N: ventana deslizante W < 2^k; si falla una trama o expira el
    temporizador, retrocede y retransmite desde la trama base.
  * Rechazo Selectivo: ventana deslizante W <= 2^(k-1); el receptor almacena en
    buffer tramas fuera de orden válidas y solo se retransmite la trama dañada.
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa time.
import time
# Importa dataclass, field desde dataclasses.
from dataclasses import dataclass, field
# Importa Enum desde enum.
from enum import Enum
# Importa Callable, Dict, List, Optional, Tuple desde typing.
from typing import Callable, Dict, List, Optional, Tuple

# Importa np.
import numpy as np

# Importa TelecomConfig desde config.
from config import TelecomConfig
# Importa explain_error_detection desde link.error_detection.
from link.error_detection import explain_error_detection
# Importa FRAME_ACK, FRAME_DATA, FRAME_NAK, Frame, expected_frame_byte_length desde link.framing.
from link.framing import (
    FRAME_ACK,
    FRAME_DATA,
    FRAME_NAK,
    Frame,
    expected_frame_byte_length,
)
# Importa decode_bytes_hamming, encode_bytes_hamming desde link.hamming.
from link.hamming import decode_bytes_hamming, encode_bytes_hamming
# Importa SimulatedChannel desde phy.channel.
from phy.channel import SimulatedChannel
# Importa FSKDemodulator, FSKModulator desde phy.fsk.
from phy.fsk import FSKDemodulator, FSKModulator
# Importa DEFAULT_PREAMBLE_BITS, bytes_to_bits, decode_sync_bits, encode_sync_bits, find_preamble_offset desde phy.sync.
from phy.sync import (
    DEFAULT_PREAMBLE_BITS,
    bytes_to_bits,
    decode_sync_bits,
    encode_sync_bits,
    find_preamble_offset,
)


# Define «SenderState», que agrupa este paso para reutilizarlo dentro del módulo.
class SenderState(str, Enum):
    # Fija «IDLE».
    IDLE = "IDLE"
    # Fija «SENDING».
    SENDING = "SENDING"
    # Fija «WAIT_ACK».
    WAIT_ACK = "WAIT_ACK"
    # Fija «RETRANSMITTING».
    RETRANSMITTING = "RETRANSMITTING"
    # Fija «DONE».
    DONE = "DONE"
    # Fija «ERROR».
    ERROR = "ERROR"


# Define «ReceiverState», que agrupa este paso para reutilizarlo dentro del módulo.
class ReceiverState(str, Enum):
    # Fija «LISTENING».
    LISTENING = "LISTENING"
    # Fija «RECEIVING».
    RECEIVING = "RECEIVING"
    # Fija «VERIFYING».
    VERIFYING = "VERIFYING"
    # Fija «SEND_ACK».
    SEND_ACK = "SEND_ACK"
    # Fija «SEND_NAK».
    SEND_NAK = "SEND_NAK"
    # Fija «COMPLETE».
    COMPLETE = "COMPLETE"
    # Fija «ERROR».
    ERROR = "ERROR"


@dataclass
class TransmissionResult:
    """Resultado completo de una sesión de transmisión con métricas y trazas."""

    # Fija «success».
    success: bool
    # Fija «sent_text».
    sent_text: str
    # Fija «received_text».
    received_text: str
    # Fija el estado del emisor.
    sender_state: str
    # Fija el estado del receptor.
    receiver_state: str
    # Fija «error_message».
    error_message: str = ""
    # Fija «frames_log» con el resultado de «field».
    frames_log: List[Dict[str, object]] = field(default_factory=list)
    # Fija «arq_timeline» con el resultado de «field».
    arq_timeline: List[Dict[str, object]] = field(default_factory=list)
    # Fija «protocol_logs» con el resultado de «field».
    protocol_logs: List[str] = field(default_factory=list)
    # Fija «sent_bits» con el resultado de «field».
    sent_bits: List[int] = field(default_factory=list)
    # Fija «received_bits» con el resultado de «field».
    received_bits: List[int] = field(default_factory=list)
    # Fija «hamming_summary» con el resultado de «field».
    hamming_summary: Dict[str, object] = field(default_factory=dict)
    # Fija «detection_explanation» con el resultado de «field».
    detection_explanation: Dict[str, object] = field(default_factory=dict)
    # Fija «last_tx_waveform» con el resultado de «field».
    last_tx_waveform: List[float] = field(default_factory=list)
    # Fija «last_rx_waveform» con el resultado de «field».
    last_rx_waveform: List[float] = field(default_factory=list)
    # Fija «metrics» con el resultado de «field».
    metrics: Dict[str, float] = field(default_factory=dict)


# Modela el intercambio de tramas, respuestas y reintentos del laboratorio original.
class ARQSession:
    """
    Orquesta la transmisión completa sobre el canal físico (simulado o real mediante
    un callback `audio_exchange_fn`).
    """

    # Define «__init__», que agrupa este paso para reutilizarlo dentro del módulo.
    def __init__(
        self,
        cfg: TelecomConfig,
        channel: Optional[SimulatedChannel] = None,
        rng_seed: Optional[int] = None,
    ) -> None:
        # Comprueba la compatibilidad de los parámetros antes de usarlos.
        cfg.validate()
        # Fija la configuración del enlace.
        self.cfg = cfg
        # Fija «channel».
        self.channel = channel or SimulatedChannel(sample_rate=cfg.sample_rate, seed=rng_seed)
        # Fija el generador de perturbaciones de la prueba con el resultado de «default_rng».
        self.rng = np.random.default_rng(rng_seed)
        # Fija el estado del emisor.
        self.sender_state = SenderState.IDLE
        # Fija el estado del receptor.
        self.receiver_state = ReceiverState.LISTENING

    def _use_hamming(self) -> Tuple[bool, bool]:
        """Retorna (usa_hamming, es_extendido_84)."""
        # Fija «ec».
        ec = self.cfg.error_correction
        # Comprueba si ec in ('hamming74', 'hamming74_arq').
        if ec in ("hamming74", "hamming74_arq"):
            # Devuelve el valor calculado a quien invocó esta función.
            return True, False
        # Comprueba si ec in ('hamming84', 'hamming84_arq').
        if ec in ("hamming84", "hamming84_arq"):
            # Devuelve el valor calculado a quien invocó esta función.
            return True, True
        # Devuelve el valor calculado a quien invocó esta función.
        return False, False

    def _effective_arq_mode(self) -> str:
        """Determina el modo ARQ efectivo considerando dirección y Hamming."""
        # Comprueba si self.cfg.transmission_direction == 'simplex'.
        if self.cfg.transmission_direction == "simplex":
            # Devuelve el valor calculado a quien invocó esta función.
            return "ninguna"
        # Fija «ec».
        ec = self.cfg.error_correction
        # Comprueba si ec in ('ninguna', 'hamming74', 'hamming84').
        if ec in ("ninguna", "hamming74", "hamming84"):
            # Devuelve el valor calculado a quien invocó esta función.
            return "ninguna"
        # Comprueba si ec in ('hamming74_arq', 'hamming84_arq').
        if ec in ("hamming74_arq", "hamming84_arq"):
            # Devuelve el valor calculado a quien invocó esta función.
            return "stop_and_wait"
        # Devuelve «ec» a quien invocó esta función.
        return ec

    # Convierte la trama binaria en muestras FSK y prepara sus marcas de sincronización.
    def _modulate_frame(self, frame: Frame, is_ack_band: bool = False) -> Tuple[np.ndarray, List[int]]:
        """Convierte una Frame en señal de audio FSK según modo serie/paralelo y sincronización."""
        # Fija «raw» con el resultado de «to_bytes».
        raw = frame.to_bytes(self.cfg.error_detection)
        # Fija la secuencia de ceros y unos con el resultado de «encode_sync_bits».
        bits = encode_sync_bits(
            raw,
            self.cfg.sync_mode,
            # Pasa el parámetro «isochronous_gap_symbols» a esta operación.
            isochronous_gap_symbols=self.cfg.isochronous_gap_symbols,
        )
        # Fija «mod» con el resultado de «FSKModulator».
        mod = FSKModulator(
            # Pasa las muestras de audio por segundo a esta operación.
            sample_rate=self.cfg.sample_rate,
            # Pasa el parámetro «baud_rate» a esta operación.
            baud_rate=self.cfg.baud_rate,
            # Pasa el parámetro «freq_0» a esta operación.
            freq_0=self.cfg.ack_freq_0 if is_ack_band else self.cfg.freq_0,
            # Pasa el parámetro «freq_1» a esta operación.
            freq_1=self.cfg.ack_freq_1 if is_ack_band else self.cfg.freq_1,
            # Pasa el parámetro «amplitude» a esta operación.
            amplitude=self.cfg.amplitude,
            # Pasa el parámetro «parallel_freqs» a esta operación.
            parallel_freqs=self.cfg.parallel_freqs,
        )
        # Comprueba si self.cfg.transmission_mode == 'paralelo' and (not is_ack_band).
        if self.cfg.transmission_mode == "paralelo" and not is_ack_band:
            # En paralelo enviamos preámbulo en serie para sincronización robusta + datos en paralelo
            pre_audio = mod.modulate_serial(DEFAULT_PREAMBLE_BITS)
            # Fija «data_bits» con la parte indicada de la secuencia de ceros y unos.
            data_bits = bits[len(DEFAULT_PREAMBLE_BITS) :]
            # Fija «data_audio» con el resultado de «modulate_parallel».
            data_audio = mod.modulate_parallel(data_bits)
            # Fija «audio» con el resultado de «concatenate».
            audio = np.concatenate([pre_audio, data_audio])
        else:
            # Fija «audio» con el resultado de «modulate_serial».
            audio = mod.modulate_serial(bits)
        # Pequeño silencio de guarda inicial para simular latencia acústica
        guard = np.zeros(int(0.01 * self.cfg.sample_rate), dtype=np.float32)
        # Devuelve «concatenate, bits» a quien invocó esta función.
        return np.concatenate([guard, audio, guard]), bits

    # Reconstruye la trama desde PCM y prepara información sobre los errores.
    def _demodulate_frame(
        self,
        rx_audio: np.ndarray,
        expected_payload_len: int,
        is_ack_band: bool = False,
    ) -> Tuple[Frame, List[int]]:
        """Detecta preámbulo, demodula bits y reconstruye la Frame."""
        # Fija «f0».
        f0 = self.cfg.ack_freq_0 if is_ack_band else self.cfg.freq_0
        # Fija «f1».
        f1 = self.cfg.ack_freq_1 if is_ack_band else self.cfg.freq_1

        # Fija «offset, score» con el resultado de «find_preamble_offset».
        offset, score = find_preamble_offset(
            rx_audio,
            # Pasa las muestras de audio por segundo a esta operación.
            sample_rate=self.cfg.sample_rate,
            # Pasa el parámetro «baud_rate» a esta operación.
            baud_rate=self.cfg.baud_rate,
            # Pasa el parámetro «freq_0» a esta operación.
            freq_0=f0,
            # Pasa el parámetro «freq_1» a esta operación.
            freq_1=f1,
        )
        # Comprueba si offset < 0.
        if offset < 0:
            # Devuelve «Frame» a quien invocó esta función.
            return (
                Frame(
                    # Pasa el parámetro «frame_type» a esta operación.
                    frame_type=0,
                    # Pasa el parámetro «seq_num» a esta operación.
                    seq_num=0,
                    # Pasa los datos útiles de la trama a esta operación.
                    payload=b"",
                    # Pasa el parámetro «valid» a esta operación.
                    valid=False,
                    # Pasa el parámetro «error_reason» a esta operación.
                    error_reason="No se detectó preámbulo válido (silencio o ruido extremo).",
                ),
                [],
            )

        # Fija «total_bytes» con el resultado de «expected_frame_byte_length».
        total_bytes = expected_frame_byte_length(expected_payload_len, self.cfg.error_detection)
        # Comprueba si self.cfg.sync_mode == 'asincrona'.
        if self.cfg.sync_mode == "asincrona":
            # Fija «num_data_bits».
            num_data_bits = total_bytes * 10
        # Comprueba si self.cfg.sync_mode == 'isocrona'.
        elif self.cfg.sync_mode == "isocrona":
            # Fija «num_data_bits».
            num_data_bits = total_bytes * (8 + max(1, self.cfg.isochronous_gap_symbols))
        else:
            # Fija «num_data_bits».
            num_data_bits = total_bytes * 8

        # Fija «demod» con el resultado de «FSKDemodulator».
        demod = FSKDemodulator(
            # Pasa las muestras de audio por segundo a esta operación.
            sample_rate=self.cfg.sample_rate,
            # Pasa el parámetro «baud_rate» a esta operación.
            baud_rate=self.cfg.baud_rate,
            # Pasa el parámetro «freq_0» a esta operación.
            freq_0=f0,
            # Pasa el parámetro «freq_1» a esta operación.
            freq_1=f1,
            # Pasa el parámetro «parallel_freqs» a esta operación.
            parallel_freqs=self.cfg.parallel_freqs,
        )
        # Comprueba si self.cfg.transmission_mode == 'paralelo' and (not is_ack_band).
        if self.cfg.transmission_mode == "paralelo" and not is_ack_band:
            # Importa math.
            import math
            # Fija «num_bytes_needed» con el resultado de «ceil».
            num_bytes_needed = math.ceil(num_data_bits / 8)
            # Fija «rx_bits, _» con el resultado de «demodulate_parallel».
            rx_bits, _ = demod.demodulate_parallel(rx_audio[offset:], num_bytes=num_bytes_needed)
            # Fija «rx_bits» con la parte indicada de «rx_bits».
            rx_bits = rx_bits[:num_data_bits]
        else:
            # Fija «rx_bits, _» con el resultado de «demodulate_serial».
            rx_bits, _ = demod.demodulate_serial(rx_audio[offset:], num_bits=num_data_bits)

        # Fija «decoded_bytes, framing_errors» con el resultado de «decode_sync_bits».
        decoded_bytes, framing_errors = decode_sync_bits(
            rx_bits,
            self.cfg.sync_mode,
            # Pasa el parámetro «isochronous_gap_symbols» a esta operación.
            isochronous_gap_symbols=self.cfg.isochronous_gap_symbols,
        )
        # Fija la unidad de envío con datos y control con el resultado de «from_bytes».
        frame = Frame.from_bytes(decoded_bytes, self.cfg.error_detection)
        # Comprueba si framing_errors > 0 and frame.valid.
        if framing_errors > 0 and frame.valid:
            # Fija «error_reason».
            frame.error_reason = f"Advertencia: {framing_errors} error(es) de bit inicio/parada."
        # Devuelve la unidad de envío con datos y control a quien invocó esta función.
        return frame, DEFAULT_PREAMBLE_BITS + rx_bits

    def _corrupt_bits_in_audio_if_needed(self, bits: List[int]) -> List[int]:
        """Inyecta BER artificial si `bit_corruption_prob > 0`."""
        # Fija «prob».
        prob = self.cfg.perturbations.bit_corruption_prob
        # Comprueba si not self.cfg.perturbations.enabled or prob <= 0.0.
        if not self.cfg.perturbations.enabled or prob <= 0.0:
            # Devuelve la secuencia de ceros y unos a quien invocó esta función.
            return bits
        # Fija la salida acumulada con el resultado de «list».
        out = list(bits)
        # Procesa cada «i» de «range».
        for i in range(len(DEFAULT_PREAMBLE_BITS), len(out)):
            # Comprueba si self.rng.random() < prob.
            if self.rng.random() < prob:
                # Actualiza la salida acumulada.
                out[i] ^= 1
        # Devuelve la salida acumulada a quien invocó esta función.
        return out

    # Simula la entrega del mensaje y reúne eventos, señales y métricas.
    def run_simulated(
        self,
        text: str,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> TransmissionResult:
        """
        Ejecuta una transmisión completa de `text` (UTF-8) sobre el canal simulado.
        Maneja mensajes vacíos, largos, Unicode/emojis, escenarios de falla y métricas.
        """
        # Fija «t_start» con el resultado de «perf_counter».
        t_start = time.perf_counter()
        # Prepara «logs» como colección vacía para acumular resultados.
        logs: List[str] = []

        # Define «log», que agrupa este paso para reutilizarlo dentro del módulo.
        def log(msg: str) -> None:
            # Incorpora el resultado a «logs».
            logs.append(msg)
            # Comprueba si on_log.
            if on_log:
                # Ejecuta «on_log» en esta etapa.
                on_log(msg)

        # Comprueba si text == ''.
        if text == "":
            # Fija el estado del emisor.
            self.sender_state = SenderState.ERROR
            # Devuelve «TransmissionResult» a quien invocó esta función.
            return TransmissionResult(
                # Pasa el parámetro «success» a esta operación.
                success=False,
                # Pasa el parámetro «sent_text» a esta operación.
                sent_text="",
                # Pasa el parámetro «received_text» a esta operación.
                received_text="",
                # Pasa el estado del emisor a esta operación.
                sender_state=self.sender_state.value,
                # Pasa el estado del receptor a esta operación.
                receiver_state=self.receiver_state.value,
                # Pasa el parámetro «error_message» a esta operación.
                error_message="El mensaje está vacío. Ingresa al menos 1 carácter.",
                # Pasa el parámetro «protocol_logs» a esta operación.
                protocol_logs=["[ERROR] Mensaje vacío rechazado antes de transmitir."],
            )

        # Fija «raw_utf8» con el resultado de «encode».
        raw_utf8 = text.encode("utf-8")
        # Fija «use_hamming, hamming_ext» con el resultado de «_use_hamming».
        use_hamming, hamming_ext = self._use_hamming()
        # Fija «arq_mode» con el resultado de «_effective_arq_mode».
        arq_mode = self._effective_arq_mode()
        # Fija «seq_mod».
        seq_mod = 1 << self.cfg.seq_bits

        # Fragmentación en tramas
        chunk_size = self.cfg.frame_payload_size
        # Fija «chunks».
        chunks = [raw_utf8[i : i + chunk_size] for i in range(0, len(raw_utf8), chunk_size)]
        # Fija «total_frames» con el resultado de «len».
        total_frames = len(chunks)

        # Prepara «frames_log» como colección vacía para acumular resultados.
        frames_log: List[Dict[str, object]] = []
        # Prepara «timeline» como colección vacía para acumular resultados.
        timeline: List[Dict[str, object]] = []
        # Prepara «all_tx_bits» como colección vacía para acumular resultados.
        all_tx_bits: List[int] = []
        # Prepara «all_rx_bits» como colección vacía para acumular resultados.
        all_rx_bits: List[int] = []
        # Fija «hamming_traces_total».
        hamming_traces_total: Dict[str, object] = {
            "enabled": use_hamming,
            "extended": hamming_ext,
            "corrected_bits": 0,
            "double_errors_detected": 0,
            "traces": [],
        }
        # Prepara «last_tx_wave» como colección vacía para acumular resultados.
        last_tx_wave: List[float] = []
        # Prepara «last_rx_wave» como colección vacía para acumular resultados.
        last_rx_wave: List[float] = []
        # Prepara «snr_samples» como colección vacía para acumular resultados.
        snr_samples: List[float] = []
        # Prepara «att_samples» como colección vacía para acumular resultados.
        att_samples: List[float] = []

        # Fija «retransmissions».
        retransmissions = 0
        # Fija «frame_errors».
        frame_errors = 0
        # Prepara «received_chunks» como colección vacía para acumular resultados.
        received_chunks: Dict[int, bytes] = {}
        # Prepara «detection_expl» como colección vacía para acumular resultados.
        detection_expl: Dict[str, object] = {}

        # Ejecuta «log» en esta etapa.
        log(
            f"[INIT] Iniciando transmisión ({self.cfg.transmission_direction.upper()}, "
            f"{self.cfg.transmission_mode.upper()}, {self.cfg.sync_mode.upper()}, "
            f"det={self.cfg.error_detection}, corr={self.cfg.error_correction}, tramas={total_frames})."
        )

        # Preparación de tramas (aplicando Hamming por trama si está activo)
        tx_frames: List[Frame] = []
        # Procesa cada «idx, ch» de «enumerate».
        for idx, ch in enumerate(chunks):
            # Fija los datos útiles de la trama.
            payload = ch
            # Comprueba si use_hamming.
            if use_hamming:
                # Fija «payload, _» con el resultado de «encode_bytes_hamming».
                payload, _ = encode_bytes_hamming(ch, extended=hamming_ext)
            # Incorpora el resultado a «tx_frames».
            tx_frames.append(Frame(frame_type=FRAME_DATA, seq_num=idx % seq_mod, payload=payload))

        # Comprueba si tx_frames.
        if tx_frames:
            # Fija «sample_protected».
            sample_protected = (
                bytes([tx_frames[0].frame_type, tx_frames[0].seq_num, len(tx_frames[0].payload)])
                + tx_frames[0].payload
            )
            # Fija «detection_expl» con el resultado de «explain_error_detection».
            detection_expl = explain_error_detection(sample_protected, self.cfg.error_detection)

        # Control de ventana deslizante
        base = 0
        # Fija «next_idx».
        next_idx = 0
        # Fija «window».
        window = 1 if arq_mode in ("ninguna", "stop_and_wait") else self.cfg.window_size
        # Fija «retries_for_base».
        retries_for_base = 0
        # Fija «expected_rx_idx».
        expected_rx_idx = 0
        # Fija «perturb».
        perturb = self.cfg.perturbations
        # Fija «abort_at».
        abort_at = total_frames // 2 if (perturb.enabled and perturb.abort_mid_transmission and total_frames > 1) else -1

        # Fija el estado del emisor.
        self.sender_state = SenderState.SENDING
        # Fija el estado del receptor.
        self.receiver_state = ReceiverState.LISTENING

        # Repite el bloque mientras base < total_frames.
        while base < total_frames:
            # Comprueba si abort_at != -1 and base >= abort_at.
            if abort_at != -1 and base >= abort_at:
                # Fija el estado del emisor.
                self.sender_state = SenderState.ERROR
                # Fija el estado del receptor.
                self.receiver_state = ReceiverState.ERROR
                # Ejecuta «log» en esta etapa.
                log("[ABORT] Transmisión cortada a la mitad por escenario de prueba.")
                # Devuelve «TransmissionResult» a quien invocó esta función.
                return TransmissionResult(
                    # Pasa el parámetro «success» a esta operación.
                    success=False,
                    # Pasa el parámetro «sent_text» a esta operación.
                    sent_text=text,
                    # Pasa el parámetro «received_text» a esta operación.
                    received_text=b"".join(
                        received_chunks[i] for i in sorted(received_chunks)
                    ).decode("utf-8", errors="replace"),
                    # Pasa el estado del emisor a esta operación.
                    sender_state=self.sender_state.value,
                    # Pasa el estado del receptor a esta operación.
                    receiver_state=self.receiver_state.value,
                    # Pasa el parámetro «error_message» a esta operación.
                    error_message="Transmisión interrumpida a la mitad (conexión perdida).",
                    # Pasa el parámetro «frames_log» a esta operación.
                    frames_log=frames_log,
                    # Pasa el parámetro «arq_timeline» a esta operación.
                    arq_timeline=timeline,
                    # Pasa el parámetro «protocol_logs» a esta operación.
                    protocol_logs=logs,
                    # Pasa el parámetro «sent_bits» a esta operación.
                    sent_bits=all_tx_bits,
                    # Pasa el parámetro «received_bits» a esta operación.
                    received_bits=all_rx_bits,
                    # Pasa el parámetro «hamming_summary» a esta operación.
                    hamming_summary=hamming_traces_total,
                    # Pasa el parámetro «detection_explanation» a esta operación.
                    detection_explanation=detection_expl,
                    # Pasa el parámetro «last_tx_waveform» a esta operación.
                    last_tx_waveform=last_tx_wave,
                    # Pasa el parámetro «last_rx_waveform» a esta operación.
                    last_rx_waveform=last_rx_wave,
                )

            # Enviar tramas dentro de la ventana
            window_end = min(total_frames, base + window)
            # Repite el bloque mientras next_idx < window_end.
            while next_idx < window_end:
                # Fija la unidad de envío con datos y control con la parte indicada de «tx_frames».
                frame = tx_frames[next_idx]
                # Fija el estado del emisor.
                self.sender_state = SenderState.SENDING
                # Fija «tx_audio, tx_bits» con el resultado de «_modulate_frame».
                tx_audio, tx_bits = self._modulate_frame(frame, is_ack_band=False)

                # Escenario: corrupción intencional de CRC o BER artificial
                eff_bits = list(self._corrupt_bits_in_audio_if_needed(tx_bits))
                # Comprueba si perturb.enabled and perturb.corrupt_next_crc.
                if perturb.enabled and perturb.corrupt_next_crc:
                    # Fija «corrupt_next_crc».
                    perturb.corrupt_next_crc = False
                    # Actualiza «eff_bits».
                    eff_bits[-10] ^= 1
                    # Ejecuta «log» en esta etapa.
                    log(f"[ESCENARIO] CRC/bit corrompido intencionalmente en trama #{next_idx}.")

                # Comprueba si eff_bits != tx_bits.
                if eff_bits != tx_bits:
                    # Fija «mod» con el resultado de «FSKModulator».
                    mod = FSKModulator(
                        # Pasa las muestras de audio por segundo a esta operación.
                        sample_rate=self.cfg.sample_rate,
                        # Pasa el parámetro «baud_rate» a esta operación.
                        baud_rate=self.cfg.baud_rate,
                        # Pasa el parámetro «freq_0» a esta operación.
                        freq_0=self.cfg.freq_0,
                        # Pasa el parámetro «freq_1» a esta operación.
                        freq_1=self.cfg.freq_1,
                        # Pasa el parámetro «amplitude» a esta operación.
                        amplitude=self.cfg.amplitude,
                        # Pasa el parámetro «parallel_freqs» a esta operación.
                        parallel_freqs=self.cfg.parallel_freqs,
                    )
                    # Comprueba si self.cfg.transmission_mode == 'paralelo'.
                    if self.cfg.transmission_mode == "paralelo":
                        # Fija «tx_audio_eff» con el resultado de «concatenate».
                        tx_audio_eff = np.concatenate([
                            mod.modulate_serial(eff_bits[: len(DEFAULT_PREAMBLE_BITS)]),
                            mod.modulate_parallel(eff_bits[len(DEFAULT_PREAMBLE_BITS) :]),
                        ])
                    else:
                        # Fija «tx_audio_eff» con el resultado de «modulate_serial».
                        tx_audio_eff = mod.modulate_serial(eff_bits)
                    # Fija «guard» con el resultado de «zeros».
                    guard = np.zeros(int(0.01 * self.cfg.sample_rate), dtype=np.float32)
                    # Fija «tx_audio» con el resultado de «concatenate».
                    tx_audio = np.concatenate([guard, tx_audio_eff, guard])

                # Incorpora el resultado a «all_tx_bits».
                all_tx_bits.extend(tx_bits)
                # Fija «last_tx_wave» con el resultado de «tolist».
                last_tx_wave = tx_audio[:1500].tolist()

                # Pérdida artificial de trama
                frame_lost = (
                    perturb.enabled
                    and perturb.frame_loss_prob > 0.0
                    and self.rng.random() < perturb.frame_loss_prob
                )

                # Comprueba si frame_lost.
                if frame_lost:
                    # Fija «rx_audio» con el resultado de «zeros_like».
                    rx_audio = np.zeros_like(tx_audio)
                    # Ejecuta «log» en esta etapa.
                    log(f"[CANAL] Trama #{next_idx} (seq={frame.seq_num}) perdida en el medio.")
                else:
                    # Fija «rx_audio» con el resultado de «transmit».
                    rx_audio = self.channel.transmit(tx_audio, perturb)
                    # Incorpora el resultado a «snr_samples».
                    snr_samples.append(self.channel.last_stats["snr_estimated_db"])
                    # Incorpora el resultado a «att_samples».
                    att_samples.append(self.channel.last_stats["attenuation_measured_db"])

                # Fija «last_rx_wave» con el resultado de «tolist».
                last_rx_wave = rx_audio[:1500].tolist()
                # Fija el estado del receptor.
                self.receiver_state = ReceiverState.VERIFYING
                # Fija «rx_frame, rx_bits» con el resultado de «_demodulate_frame».
                rx_frame, rx_bits = self._demodulate_frame(
                    rx_audio, expected_payload_len=len(frame.payload), is_ack_band=False
                )
                # Comprueba si rx_bits.
                if rx_bits:
                    # Incorpora el resultado a «all_rx_bits».
                    all_rx_bits.extend(rx_bits[: len(tx_bits)])
                else:
                    # Incorpora el resultado a «all_rx_bits».
                    all_rx_bits.extend([0] * len(tx_bits))

                # Si Hamming está activo, intentar corrección local
                decoded_payload = rx_frame.payload
                # Fija «ham_corrected_here».
                ham_corrected_here = 0
                # Comprueba si use_hamming and rx_frame.payload.
                if use_hamming and rx_frame.payload:
                    # Fija «decoded_payload, h_sum» con el resultado de «decode_bytes_hamming».
                    decoded_payload, h_sum = decode_bytes_hamming(
                        rx_frame.payload, extended=hamming_ext
                    )
                    # Fija «ham_corrected_here» con el resultado de «int».
                    ham_corrected_here = int(h_sum["corrected_bits"])
                    # Actualiza «hamming_traces_total».
                    hamming_traces_total["corrected_bits"] += ham_corrected_here
                    # Actualiza «hamming_traces_total» con el resultado de «int».
                    hamming_traces_total["double_errors_detected"] += int(
                        h_sum["double_errors_detected"]
                    )
                    # Comprueba si not hamming_traces_total['traces'].
                    if not hamming_traces_total["traces"]:
                        # Fija «hamming_traces_total» con la parte indicada de «h_sum».
                        hamming_traces_total["traces"] = h_sum["traces"]

                # Fija «ts_ms» con el resultado de «round».
                ts_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
                # Incorpora el resultado a «timeline».
                timeline.append(
                    {
                        "ts_ms": ts_ms,
                        "direction": "TX->RX",
                        "label": f"DATA seq={frame.seq_num}",
                        "seq": frame.seq_num,
                        "status": "LOST" if frame_lost else ("OK" if rx_frame.valid else "ERR"),
                        "window": [base % seq_mod, (window_end - 1) % seq_mod],
                    }
                )

                # Comprueba si rx_frame.valid and (not frame_lost).
                if rx_frame.valid and not frame_lost:
                    # En GBN solo aceptamos en orden; en SR o Simplex/SW almacenamos
                    if arq_mode == "go_back_n" and next_idx != expected_rx_idx:
                        # Fija «status_str».
                        status_str = "FUERA_DE_ORDEN"
                        # Ejecuta «log» en esta etapa.
                        log(
                            f"[RX] Trama seq={rx_frame.seq_num} descartada por GBN "
                            f"(esperaba idx={expected_rx_idx})."
                        )
                    else:
                        # Fija «received_chunks».
                        received_chunks[next_idx] = decoded_payload
                        # Comprueba si next_idx == expected_rx_idx.
                        if next_idx == expected_rx_idx:
                            # Repite el bloque mientras expected_rx_idx in received_chunks.
                            while expected_rx_idx in received_chunks:
                                # Actualiza «expected_rx_idx».
                                expected_rx_idx += 1
                        # Fija «status_str».
                        status_str = "CORREGIDA" if ham_corrected_here > 0 else "OK"
                        # Ejecuta «log» en esta etapa.
                        log(
                            f"[RX] Trama #{next_idx} (seq={rx_frame.seq_num}) recibida [{status_str}]."
                        )
                else:
                    # Actualiza «frame_errors».
                    frame_errors += 1
                    # Fija «status_str».
                    status_str = "PERDIDA" if frame_lost else "ERROR"
                    # Ejecuta «log» en esta etapa.
                    log(f"[RX] Fallo en trama #{next_idx}: {rx_frame.error_reason}")

                # Incorpora el resultado a «frames_log».
                frames_log.append(
                    {
                        "index": next_idx,
                        "seq": frame.seq_num,
                        "type": "DATA",
                        "payload_preview": chunks[next_idx].decode("utf-8", errors="replace"),
                        "check_calc": rx_frame.expected_check_bytes.hex(),
                        "check_rx": rx_frame.check_bytes.hex(),
                        "status": status_str,
                        "hamming_corrected": ham_corrected_here,
                    }
                )
                # Actualiza «next_idx».
                next_idx += 1

            # Fase de retorno (ACK / NAK) si aplica ARQ
            if arq_mode == "ninguna":
                # En Simplex / sin ARQ avanzamos sin esperar confirmación
                base = window_end
                # Pasa a la siguiente iteración.
                continue

            # Fija el estado del emisor.
            self.sender_state = SenderState.WAIT_ACK
            # Fija «all_window_acked».
            all_window_acked = True
            # Procesa cada «check_idx» de «range».
            for check_idx in range(base, window_end):
                # Fija «ack_ok».
                ack_ok = check_idx in received_chunks
                # Escenario: perder ACK intencionalmente
                ack_lost = False
                # Comprueba si perturb.enabled and perturb.drop_next_ack and ack_ok.
                if perturb.enabled and perturb.drop_next_ack and ack_ok:
                    # Fija «drop_next_ack».
                    perturb.drop_next_ack = False
                    # Fija «ack_lost».
                    ack_lost = True
                    # Ejecuta «log» en esta etapa.
                    log(f"[ESCENARIO] ACK para trama #{check_idx} perdido en el canal.")

                # Fija «ack_frame» con el resultado de «Frame».
                ack_frame = Frame(
                    # Pasa el parámetro «frame_type» a esta operación.
                    frame_type=FRAME_ACK if ack_ok else FRAME_NAK,
                    # Pasa el parámetro «seq_num» a esta operación.
                    seq_num=tx_frames[check_idx].seq_num,
                    # Pasa los datos útiles de la trama a esta operación.
                    payload=b"",
                )
                # Fija «is_fdx».
                is_fdx = self.cfg.transmission_direction == "full_duplex"
                # Fija «ack_audio, _» con el resultado de «_modulate_frame».
                ack_audio, _ = self._modulate_frame(ack_frame, is_ack_band=is_fdx)
                # Comprueba si ack_lost.
                if ack_lost:
                    # Fija «ack_rx» con el resultado de «zeros_like».
                    ack_rx = np.zeros_like(ack_audio)
                else:
                    # Fija «ack_rx» con el resultado de «transmit».
                    ack_rx = self.channel.transmit(ack_audio, perturb)

                # Fija «rx_ack_frame, _» con el resultado de «_demodulate_frame».
                rx_ack_frame, _ = self._demodulate_frame(
                    ack_rx, expected_payload_len=0, is_ack_band=is_fdx
                )
                # Fija «ts_ms» con el resultado de «round».
                ts_ms = round((time.perf_counter() - t_start) * 1000.0, 1)

                # Comprueba si ack_ok and (not ack_lost) and rx_ack_frame.valid and (rx_ack_frame.frame_type == FRAME_ACK).
                if ack_ok and not ack_lost and rx_ack_frame.valid and rx_ack_frame.frame_type == FRAME_ACK:
                    # Incorpora el resultado a «timeline».
                    timeline.append(
                        {
                            "ts_ms": ts_ms,
                            "direction": "RX->TX",
                            "label": f"ACK seq={ack_frame.seq_num}",
                            "seq": ack_frame.seq_num,
                            "status": "ACK",
                            "window": [base % seq_mod, (window_end - 1) % seq_mod],
                        }
                    )
                    # Comprueba si check_idx == base.
                    if check_idx == base:
                        # Actualiza la primera trama de la ventana.
                        base += 1
                        # Fija «retries_for_base».
                        retries_for_base = 0
                else:
                    # Fija «all_window_acked».
                    all_window_acked = False
                    # Fija «kind».
                    kind = "TIMEOUT" if ack_lost or not rx_ack_frame.valid else "NAK"
                    # Incorpora el resultado a «timeline».
                    timeline.append(
                        {
                            "ts_ms": ts_ms,
                            "direction": "RX->TX",
                            "label": f"{kind} seq={ack_frame.seq_num}",
                            "seq": ack_frame.seq_num,
                            "status": kind,
                            "window": [base % seq_mod, (window_end - 1) % seq_mod],
                        }
                    )
                    # Ejecuta «log» en esta etapa.
                    log(f"[ARQ] {kind} en trama #{check_idx} (seq={ack_frame.seq_num}).")
                    # Comprueba si arq_mode == 'selective_repeat'.
                    if arq_mode == "selective_repeat":
                        # En Rechazo Selectivo solo retransmitimos esta trama específica
                        next_idx = check_idx
                        # Fija la primera trama de la ventana.
                        base = check_idx
                    else:
                        # Stop-and-Wait o Go-Back-N retroceden a `base`
                        next_idx = base
                    # Termina el recorrido en este punto.
                    break

            # Comprueba si not all_window_acked.
            if not all_window_acked:
                # Actualiza «retries_for_base».
                retries_for_base += 1
                # Actualiza «retransmissions».
                retransmissions += 1
                # Fija el estado del emisor.
                self.sender_state = SenderState.RETRANSMITTING
                # Comprueba si retries_for_base > self.cfg.max_retries.
                if retries_for_base > self.cfg.max_retries:
                    # Fija el estado del emisor.
                    self.sender_state = SenderState.ERROR
                    # Fija el estado del receptor.
                    self.receiver_state = ReceiverState.ERROR
                    # Fija «err_msg».
                    err_msg = (
                        f"Se alcanzó el máximo de reintentos ({self.cfg.max_retries}) "
                        f"en la trama #{base}."
                    )
                    # Ejecuta «log» en esta etapa.
                    log(f"[ERROR] {err_msg}")
                    # Fija «partial» con el resultado de «decode».
                    partial = b"".join(
                        received_chunks[i] for i in sorted(received_chunks)
                    ).decode("utf-8", errors="replace")
                    # Devuelve «TransmissionResult» a quien invocó esta función.
                    return TransmissionResult(
                        # Pasa el parámetro «success» a esta operación.
                        success=False,
                        # Pasa el parámetro «sent_text» a esta operación.
                        sent_text=text,
                        # Pasa el parámetro «received_text» a esta operación.
                        received_text=partial,
                        # Pasa el estado del emisor a esta operación.
                        sender_state=self.sender_state.value,
                        # Pasa el estado del receptor a esta operación.
                        receiver_state=self.receiver_state.value,
                        # Pasa el parámetro «error_message» a esta operación.
                        error_message=err_msg,
                        # Pasa el parámetro «frames_log» a esta operación.
                        frames_log=frames_log,
                        # Pasa el parámetro «arq_timeline» a esta operación.
                        arq_timeline=timeline,
                        # Pasa el parámetro «protocol_logs» a esta operación.
                        protocol_logs=logs,
                        # Pasa el parámetro «sent_bits» a esta operación.
                        sent_bits=all_tx_bits,
                        # Pasa el parámetro «received_bits» a esta operación.
                        received_bits=all_rx_bits,
                        # Pasa el parámetro «hamming_summary» a esta operación.
                        hamming_summary=hamming_traces_total,
                        # Pasa el parámetro «detection_explanation» a esta operación.
                        detection_explanation=detection_expl,
                        # Pasa el parámetro «last_tx_waveform» a esta operación.
                        last_tx_waveform=last_tx_wave,
                        # Pasa el parámetro «last_rx_waveform» a esta operación.
                        last_rx_waveform=last_rx_wave,
                    )

        # Fija «elapsed_s» con el resultado de «max».
        elapsed_s = max(1e-4, time.perf_counter() - t_start)
        # Fija «rebuilt» con el resultado de «join».
        rebuilt = b"".join(received_chunks[i] for i in sorted(received_chunks))
        # Fija «received_text» con el resultado de «decode».
        received_text = rebuilt.decode("utf-8", errors="replace")

        # Cálculo de métricas reales
        comp_len = min(len(all_tx_bits), len(all_rx_bits))
        # Fija «bit_errors» con el resultado de «sum».
        bit_errors = sum(
            1 for i in range(comp_len) if all_tx_bits[i] != all_rx_bits[i]
        )
        # Fija «ber».
        ber = (bit_errors / comp_len) if comp_len > 0 else 0.0
        # Fija «fer».
        fer = (frame_errors / max(1, len(frames_log)))
        # Fija «useful_bits».
        useful_bits = len(raw_utf8) * 8
        # Fija «total_sent_bits» con el resultado de «max».
        total_sent_bits = max(1, len(all_tx_bits))
        # Fija «theoretical_bps».
        theoretical_bps = (
            self.cfg.baud_rate * 8.0
            if self.cfg.transmission_mode == "paralelo"
            else self.cfg.baud_rate
        )
        # Throughput efectivo acústico simulado (bits útiles / duración de audio enviado)
        audio_duration_s = total_sent_bits / max(1.0, theoretical_bps)
        # Fija «effective_bps».
        effective_bps = useful_bits / max(1e-4, audio_duration_s)
        # Fija «efficiency_pct» con el resultado de «min».
        efficiency_pct = min(100.0, (useful_bits / total_sent_bits) * 100.0)

        # Fija el estado del emisor.
        self.sender_state = SenderState.DONE
        # Fija el estado del receptor.
        self.receiver_state = ReceiverState.COMPLETE
        # Fija «success».
        success = received_text == text
        # Ejecuta «log» en esta etapa.
        log(
            f"[FIN] Transmisión completada. Éxito={success}, BER={ber:.4f}, "
            f"Retransmisiones={retransmissions}."
        )

        # Devuelve «TransmissionResult» a quien invocó esta función.
        return TransmissionResult(
            # Pasa el parámetro «success» a esta operación.
            success=success,
            # Pasa el parámetro «sent_text» a esta operación.
            sent_text=text,
            # Pasa el parámetro «received_text» a esta operación.
            received_text=received_text,
            # Pasa el estado del emisor a esta operación.
            sender_state=self.sender_state.value,
            # Pasa el estado del receptor a esta operación.
            receiver_state=self.receiver_state.value,
            # Pasa el parámetro «error_message» a esta operación.
            error_message="" if success else "El mensaje recibido difiere del enviado (sin ARQ o detección).",
            # Pasa el parámetro «frames_log» a esta operación.
            frames_log=frames_log,
            # Pasa el parámetro «arq_timeline» a esta operación.
            arq_timeline=timeline,
            # Pasa el parámetro «protocol_logs» a esta operación.
            protocol_logs=logs,
            # Pasa el parámetro «sent_bits» a esta operación.
            sent_bits=all_tx_bits,
            # Pasa el parámetro «received_bits» a esta operación.
            received_bits=all_rx_bits,
            # Pasa el parámetro «hamming_summary» a esta operación.
            hamming_summary=hamming_traces_total,
            # Pasa el parámetro «detection_explanation» a esta operación.
            detection_explanation=detection_expl,
            # Pasa el parámetro «last_tx_waveform» a esta operación.
            last_tx_waveform=last_tx_wave,
            # Pasa el parámetro «last_rx_waveform» a esta operación.
            last_rx_waveform=last_rx_wave,
            # Pasa el parámetro «metrics» a esta operación.
            metrics={
                "ber": round(ber, 5),
                "fer": round(fer, 4),
                "retransmissions": float(retransmissions),
                "effective_bps": round(effective_bps, 2),
                "theoretical_bps": round(theoretical_bps, 2),
                "efficiency_pct": round(efficiency_pct, 2),
                "latency_ms": round(elapsed_s * 1000.0, 2),
                "snr_estimated_db": round(float(np.mean(snr_samples)) if snr_samples else 60.0, 2),
                "attenuation_measured_db": round(float(np.mean(att_samples)) if att_samples else 0.0, 2),
            },
        )
