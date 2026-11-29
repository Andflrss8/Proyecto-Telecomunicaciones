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

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from config import TelecomConfig
from link.error_detection import explain_error_detection
from link.framing import (
    FRAME_ACK,
    FRAME_DATA,
    FRAME_NAK,
    Frame,
    expected_frame_byte_length,
)
from link.hamming import decode_bytes_hamming, encode_bytes_hamming
from phy.channel import SimulatedChannel
from phy.fsk import FSKDemodulator, FSKModulator
from phy.sync import (
    DEFAULT_PREAMBLE_BITS,
    bytes_to_bits,
    decode_sync_bits,
    encode_sync_bits,
    find_preamble_offset,
)


class SenderState(str, Enum):
    IDLE = "IDLE"
    SENDING = "SENDING"
    WAIT_ACK = "WAIT_ACK"
    RETRANSMITTING = "RETRANSMITTING"
    DONE = "DONE"
    ERROR = "ERROR"


class ReceiverState(str, Enum):
    LISTENING = "LISTENING"
    RECEIVING = "RECEIVING"
    VERIFYING = "VERIFYING"
    SEND_ACK = "SEND_ACK"
    SEND_NAK = "SEND_NAK"
    COMPLETE = "COMPLETE"
    ERROR = "ERROR"


@dataclass
class TransmissionResult:
    """Resultado completo de una sesión de transmisión con métricas y trazas."""

    success: bool
    sent_text: str
    received_text: str
    sender_state: str
    receiver_state: str
    error_message: str = ""
    frames_log: List[Dict[str, object]] = field(default_factory=list)
    arq_timeline: List[Dict[str, object]] = field(default_factory=list)
    protocol_logs: List[str] = field(default_factory=list)
    sent_bits: List[int] = field(default_factory=list)
    received_bits: List[int] = field(default_factory=list)
    hamming_summary: Dict[str, object] = field(default_factory=dict)
    detection_explanation: Dict[str, object] = field(default_factory=dict)
    last_tx_waveform: List[float] = field(default_factory=list)
    last_rx_waveform: List[float] = field(default_factory=list)
    metrics: Dict[str, float] = field(default_factory=dict)


class ARQSession:
    """
    Orquesta la transmisión completa sobre el canal físico (simulado o real mediante
    un callback `audio_exchange_fn`).
    """

    def __init__(
        self,
        cfg: TelecomConfig,
        channel: Optional[SimulatedChannel] = None,
        rng_seed: Optional[int] = None,
    ) -> None:
        cfg.validate()
        self.cfg = cfg
        self.channel = channel or SimulatedChannel(sample_rate=cfg.sample_rate, seed=rng_seed)
        self.rng = np.random.default_rng(rng_seed)
        self.sender_state = SenderState.IDLE
        self.receiver_state = ReceiverState.LISTENING

    def _use_hamming(self) -> Tuple[bool, bool]:
        """Retorna (usa_hamming, es_extendido_84)."""
        ec = self.cfg.error_correction
        if ec in ("hamming74", "hamming74_arq"):
            return True, False
        if ec in ("hamming84", "hamming84_arq"):
            return True, True
        return False, False

    def _effective_arq_mode(self) -> str:
        """Determina el modo ARQ efectivo considerando dirección y Hamming."""
        if self.cfg.transmission_direction == "simplex":
            return "ninguna"
        ec = self.cfg.error_correction
        if ec in ("ninguna", "hamming74", "hamming84"):
            return "ninguna"
        if ec in ("hamming74_arq", "hamming84_arq"):
            return "stop_and_wait"
        return ec

    def _modulate_frame(self, frame: Frame, is_ack_band: bool = False) -> Tuple[np.ndarray, List[int]]:
        """Convierte una Frame en señal de audio FSK según modo serie/paralelo y sincronización."""
        raw = frame.to_bytes(self.cfg.error_detection)
        bits = encode_sync_bits(
            raw,
            self.cfg.sync_mode,
            isochronous_gap_symbols=self.cfg.isochronous_gap_symbols,
        )
        mod = FSKModulator(
            sample_rate=self.cfg.sample_rate,
            baud_rate=self.cfg.baud_rate,
            freq_0=self.cfg.ack_freq_0 if is_ack_band else self.cfg.freq_0,
            freq_1=self.cfg.ack_freq_1 if is_ack_band else self.cfg.freq_1,
            amplitude=self.cfg.amplitude,
            parallel_freqs=self.cfg.parallel_freqs,
        )
        if self.cfg.transmission_mode == "paralelo" and not is_ack_band:
            # En paralelo enviamos preámbulo en serie para sincronización robusta + datos en paralelo
            pre_audio = mod.modulate_serial(DEFAULT_PREAMBLE_BITS)
            data_bits = bits[len(DEFAULT_PREAMBLE_BITS) :]
            data_audio = mod.modulate_parallel(data_bits)
            audio = np.concatenate([pre_audio, data_audio])
        else:
            audio = mod.modulate_serial(bits)
        # Pequeño silencio de guarda inicial para simular latencia acústica
        guard = np.zeros(int(0.01 * self.cfg.sample_rate), dtype=np.float32)
        return np.concatenate([guard, audio, guard]), bits

    def _demodulate_frame(
        self,
        rx_audio: np.ndarray,
        expected_payload_len: int,
        is_ack_band: bool = False,
    ) -> Tuple[Frame, List[int]]:
        """Detecta preámbulo, demodula bits y reconstruye la Frame."""
        f0 = self.cfg.ack_freq_0 if is_ack_band else self.cfg.freq_0
        f1 = self.cfg.ack_freq_1 if is_ack_band else self.cfg.freq_1

        offset, score = find_preamble_offset(
            rx_audio,
            sample_rate=self.cfg.sample_rate,
            baud_rate=self.cfg.baud_rate,
            freq_0=f0,
            freq_1=f1,
        )
        if offset < 0:
            return (
                Frame(
                    frame_type=0,
                    seq_num=0,
                    payload=b"",
                    valid=False,
                    error_reason="No se detectó preámbulo válido (silencio o ruido extremo).",
                ),
                [],
            )

        total_bytes = expected_frame_byte_length(expected_payload_len, self.cfg.error_detection)
        if self.cfg.sync_mode == "asincrona":
            num_data_bits = total_bytes * 10
        elif self.cfg.sync_mode == "isocrona":
            num_data_bits = total_bytes * (8 + max(1, self.cfg.isochronous_gap_symbols))
        else:
            num_data_bits = total_bytes * 8

        demod = FSKDemodulator(
            sample_rate=self.cfg.sample_rate,
            baud_rate=self.cfg.baud_rate,
            freq_0=f0,
            freq_1=f1,
            parallel_freqs=self.cfg.parallel_freqs,
        )
        if self.cfg.transmission_mode == "paralelo" and not is_ack_band:
            import math
            num_bytes_needed = math.ceil(num_data_bits / 8)
            rx_bits, _ = demod.demodulate_parallel(rx_audio[offset:], num_bytes=num_bytes_needed)
            rx_bits = rx_bits[:num_data_bits]
        else:
            rx_bits, _ = demod.demodulate_serial(rx_audio[offset:], num_bits=num_data_bits)

        decoded_bytes, framing_errors = decode_sync_bits(
            rx_bits,
            self.cfg.sync_mode,
            isochronous_gap_symbols=self.cfg.isochronous_gap_symbols,
        )
        frame = Frame.from_bytes(decoded_bytes, self.cfg.error_detection)
        if framing_errors > 0 and frame.valid:
            frame.error_reason = f"Advertencia: {framing_errors} error(es) de bit inicio/parada."
        return frame, DEFAULT_PREAMBLE_BITS + rx_bits

    def _corrupt_bits_in_audio_if_needed(self, bits: List[int]) -> List[int]:
        """Inyecta BER artificial si `bit_corruption_prob > 0`."""
        prob = self.cfg.perturbations.bit_corruption_prob
        if not self.cfg.perturbations.enabled or prob <= 0.0:
            return bits
        out = list(bits)
        for i in range(len(DEFAULT_PREAMBLE_BITS), len(out)):
            if self.rng.random() < prob:
                out[i] ^= 1
        return out

    def run_simulated(
        self,
        text: str,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> TransmissionResult:
        """
        Ejecuta una transmisión completa de `text` (UTF-8) sobre el canal simulado.
        Maneja mensajes vacíos, largos, Unicode/emojis, escenarios de falla y métricas.
        """
        t_start = time.perf_counter()
        logs: List[str] = []

        def log(msg: str) -> None:
            logs.append(msg)
            if on_log:
                on_log(msg)

        if text == "":
            self.sender_state = SenderState.ERROR
            return TransmissionResult(
                success=False,
                sent_text="",
                received_text="",
                sender_state=self.sender_state.value,
                receiver_state=self.receiver_state.value,
                error_message="El mensaje está vacío. Ingresa al menos 1 carácter.",
                protocol_logs=["[ERROR] Mensaje vacío rechazado antes de transmitir."],
            )

        raw_utf8 = text.encode("utf-8")
        use_hamming, hamming_ext = self._use_hamming()
        arq_mode = self._effective_arq_mode()
        seq_mod = 1 << self.cfg.seq_bits

        # Fragmentación en tramas
        chunk_size = self.cfg.frame_payload_size
        chunks = [raw_utf8[i : i + chunk_size] for i in range(0, len(raw_utf8), chunk_size)]
        total_frames = len(chunks)

        frames_log: List[Dict[str, object]] = []
        timeline: List[Dict[str, object]] = []
        all_tx_bits: List[int] = []
        all_rx_bits: List[int] = []
        hamming_traces_total: Dict[str, object] = {
            "enabled": use_hamming,
            "extended": hamming_ext,
            "corrected_bits": 0,
            "double_errors_detected": 0,
            "traces": [],
        }
        last_tx_wave: List[float] = []
        last_rx_wave: List[float] = []
        snr_samples: List[float] = []
        att_samples: List[float] = []

        retransmissions = 0
        frame_errors = 0
        received_chunks: Dict[int, bytes] = {}
        detection_expl: Dict[str, object] = {}

        log(
            f"[INIT] Iniciando transmisión ({self.cfg.transmission_direction.upper()}, "
            f"{self.cfg.transmission_mode.upper()}, {self.cfg.sync_mode.upper()}, "
            f"det={self.cfg.error_detection}, corr={self.cfg.error_correction}, tramas={total_frames})."
        )

        # Preparación de tramas (aplicando Hamming por trama si está activo)
        tx_frames: List[Frame] = []
        for idx, ch in enumerate(chunks):
            payload = ch
            if use_hamming:
                payload, _ = encode_bytes_hamming(ch, extended=hamming_ext)
            tx_frames.append(Frame(frame_type=FRAME_DATA, seq_num=idx % seq_mod, payload=payload))

        if tx_frames:
            sample_protected = (
                bytes([tx_frames[0].frame_type, tx_frames[0].seq_num, len(tx_frames[0].payload)])
                + tx_frames[0].payload
            )
            detection_expl = explain_error_detection(sample_protected, self.cfg.error_detection)

        # Control de ventana deslizante
        base = 0
        next_idx = 0
        window = 1 if arq_mode in ("ninguna", "stop_and_wait") else self.cfg.window_size
        retries_for_base = 0
        expected_rx_idx = 0
        perturb = self.cfg.perturbations
        abort_at = total_frames // 2 if (perturb.enabled and perturb.abort_mid_transmission and total_frames > 1) else -1

        self.sender_state = SenderState.SENDING
        self.receiver_state = ReceiverState.LISTENING

        while base < total_frames:
            if abort_at != -1 and base >= abort_at:
                self.sender_state = SenderState.ERROR
                self.receiver_state = ReceiverState.ERROR
                log("[ABORT] Transmisión cortada a la mitad por escenario de prueba.")
                return TransmissionResult(
                    success=False,
                    sent_text=text,
                    received_text=b"".join(
                        received_chunks[i] for i in sorted(received_chunks)
                    ).decode("utf-8", errors="replace"),
                    sender_state=self.sender_state.value,
                    receiver_state=self.receiver_state.value,
                    error_message="Transmisión interrumpida a la mitad (conexión perdida).",
                    frames_log=frames_log,
                    arq_timeline=timeline,
                    protocol_logs=logs,
                    sent_bits=all_tx_bits,
                    received_bits=all_rx_bits,
                    hamming_summary=hamming_traces_total,
                    detection_explanation=detection_expl,
                    last_tx_waveform=last_tx_wave,
                    last_rx_waveform=last_rx_wave,
                )

            # Enviar tramas dentro de la ventana
            window_end = min(total_frames, base + window)
            while next_idx < window_end:
                frame = tx_frames[next_idx]
                self.sender_state = SenderState.SENDING
                tx_audio, tx_bits = self._modulate_frame(frame, is_ack_band=False)

                # Escenario: corrupción intencional de CRC o BER artificial
                eff_bits = list(self._corrupt_bits_in_audio_if_needed(tx_bits))
                if perturb.enabled and perturb.corrupt_next_crc:
                    perturb.corrupt_next_crc = False
                    eff_bits[-10] ^= 1
                    log(f"[ESCENARIO] CRC/bit corrompido intencionalmente en trama #{next_idx}.")

                if eff_bits != tx_bits:
                    mod = FSKModulator(
                        sample_rate=self.cfg.sample_rate,
                        baud_rate=self.cfg.baud_rate,
                        freq_0=self.cfg.freq_0,
                        freq_1=self.cfg.freq_1,
                        amplitude=self.cfg.amplitude,
                        parallel_freqs=self.cfg.parallel_freqs,
                    )
                    if self.cfg.transmission_mode == "paralelo":
                        tx_audio_eff = np.concatenate([
                            mod.modulate_serial(eff_bits[: len(DEFAULT_PREAMBLE_BITS)]),
                            mod.modulate_parallel(eff_bits[len(DEFAULT_PREAMBLE_BITS) :]),
                        ])
                    else:
                        tx_audio_eff = mod.modulate_serial(eff_bits)
                    guard = np.zeros(int(0.01 * self.cfg.sample_rate), dtype=np.float32)
                    tx_audio = np.concatenate([guard, tx_audio_eff, guard])

                all_tx_bits.extend(tx_bits)
                last_tx_wave = tx_audio[:1500].tolist()

                # Pérdida artificial de trama
                frame_lost = (
                    perturb.enabled
                    and perturb.frame_loss_prob > 0.0
                    and self.rng.random() < perturb.frame_loss_prob
                )

                if frame_lost:
                    rx_audio = np.zeros_like(tx_audio)
                    log(f"[CANAL] Trama #{next_idx} (seq={frame.seq_num}) perdida en el medio.")
                else:
                    rx_audio = self.channel.transmit(tx_audio, perturb)
                    snr_samples.append(self.channel.last_stats["snr_estimated_db"])
                    att_samples.append(self.channel.last_stats["attenuation_measured_db"])

                last_rx_wave = rx_audio[:1500].tolist()
                self.receiver_state = ReceiverState.VERIFYING
                rx_frame, rx_bits = self._demodulate_frame(
                    rx_audio, expected_payload_len=len(frame.payload), is_ack_band=False
                )
                if rx_bits:
                    all_rx_bits.extend(rx_bits[: len(tx_bits)])
                else:
                    all_rx_bits.extend([0] * len(tx_bits))

                # Si Hamming está activo, intentar corrección local
                decoded_payload = rx_frame.payload
                ham_corrected_here = 0
                if use_hamming and rx_frame.payload:
                    decoded_payload, h_sum = decode_bytes_hamming(
                        rx_frame.payload, extended=hamming_ext
                    )
                    ham_corrected_here = int(h_sum["corrected_bits"])
                    hamming_traces_total["corrected_bits"] += ham_corrected_here
                    hamming_traces_total["double_errors_detected"] += int(
                        h_sum["double_errors_detected"]
                    )
                    if not hamming_traces_total["traces"]:
                        hamming_traces_total["traces"] = h_sum["traces"]

                ts_ms = round((time.perf_counter() - t_start) * 1000.0, 1)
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

                if rx_frame.valid and not frame_lost:
                    # En GBN solo aceptamos en orden; en SR o Simplex/SW almacenamos
                    if arq_mode == "go_back_n" and next_idx != expected_rx_idx:
                        status_str = "FUERA_DE_ORDEN"
                        log(
                            f"[RX] Trama seq={rx_frame.seq_num} descartada por GBN "
                            f"(esperaba idx={expected_rx_idx})."
                        )
                    else:
                        received_chunks[next_idx] = decoded_payload
                        if next_idx == expected_rx_idx:
                            while expected_rx_idx in received_chunks:
                                expected_rx_idx += 1
                        status_str = "CORREGIDA" if ham_corrected_here > 0 else "OK"
                        log(
                            f"[RX] Trama #{next_idx} (seq={rx_frame.seq_num}) recibida [{status_str}]."
                        )
                else:
                    frame_errors += 1
                    status_str = "PERDIDA" if frame_lost else "ERROR"
                    log(f"[RX] Fallo en trama #{next_idx}: {rx_frame.error_reason}")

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
                next_idx += 1

            # Fase de retorno (ACK / NAK) si aplica ARQ
            if arq_mode == "ninguna":
                # En Simplex / sin ARQ avanzamos sin esperar confirmación
                base = window_end
                continue

            self.sender_state = SenderState.WAIT_ACK
            all_window_acked = True
            for check_idx in range(base, window_end):
                ack_ok = check_idx in received_chunks
                # Escenario: perder ACK intencionalmente
                ack_lost = False
                if perturb.enabled and perturb.drop_next_ack and ack_ok:
                    perturb.drop_next_ack = False
                    ack_lost = True
                    log(f"[ESCENARIO] ACK para trama #{check_idx} perdido en el canal.")

                ack_frame = Frame(
                    frame_type=FRAME_ACK if ack_ok else FRAME_NAK,
                    seq_num=tx_frames[check_idx].seq_num,
                    payload=b"",
                )
                is_fdx = self.cfg.transmission_direction == "full_duplex"
                ack_audio, _ = self._modulate_frame(ack_frame, is_ack_band=is_fdx)
                if ack_lost:
                    ack_rx = np.zeros_like(ack_audio)
                else:
                    ack_rx = self.channel.transmit(ack_audio, perturb)

                rx_ack_frame, _ = self._demodulate_frame(
                    ack_rx, expected_payload_len=0, is_ack_band=is_fdx
                )
                ts_ms = round((time.perf_counter() - t_start) * 1000.0, 1)

                if ack_ok and not ack_lost and rx_ack_frame.valid and rx_ack_frame.frame_type == FRAME_ACK:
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
                    if check_idx == base:
                        base += 1
                        retries_for_base = 0
                else:
                    all_window_acked = False
                    kind = "TIMEOUT" if ack_lost or not rx_ack_frame.valid else "NAK"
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
                    log(f"[ARQ] {kind} en trama #{check_idx} (seq={ack_frame.seq_num}).")
                    if arq_mode == "selective_repeat":
                        # En Rechazo Selectivo solo retransmitimos esta trama específica
                        next_idx = check_idx
                        base = check_idx
                    else:
                        # Stop-and-Wait o Go-Back-N retroceden a `base`
                        next_idx = base
                    break

            if not all_window_acked:
                retries_for_base += 1
                retransmissions += 1
                self.sender_state = SenderState.RETRANSMITTING
                if retries_for_base > self.cfg.max_retries:
                    self.sender_state = SenderState.ERROR
                    self.receiver_state = ReceiverState.ERROR
                    err_msg = (
                        f"Se alcanzó el máximo de reintentos ({self.cfg.max_retries}) "
                        f"en la trama #{base}."
                    )
                    log(f"[ERROR] {err_msg}")
                    partial = b"".join(
                        received_chunks[i] for i in sorted(received_chunks)
                    ).decode("utf-8", errors="replace")
                    return TransmissionResult(
                        success=False,
                        sent_text=text,
                        received_text=partial,
                        sender_state=self.sender_state.value,
                        receiver_state=self.receiver_state.value,
                        error_message=err_msg,
                        frames_log=frames_log,
                        arq_timeline=timeline,
                        protocol_logs=logs,
                        sent_bits=all_tx_bits,
                        received_bits=all_rx_bits,
                        hamming_summary=hamming_traces_total,
                        detection_explanation=detection_expl,
                        last_tx_waveform=last_tx_wave,
                        last_rx_waveform=last_rx_wave,
                    )

        elapsed_s = max(1e-4, time.perf_counter() - t_start)
        rebuilt = b"".join(received_chunks[i] for i in sorted(received_chunks))
        received_text = rebuilt.decode("utf-8", errors="replace")

        # Cálculo de métricas reales
        comp_len = min(len(all_tx_bits), len(all_rx_bits))
        bit_errors = sum(
            1 for i in range(comp_len) if all_tx_bits[i] != all_rx_bits[i]
        )
        ber = (bit_errors / comp_len) if comp_len > 0 else 0.0
        fer = (frame_errors / max(1, len(frames_log)))
        useful_bits = len(raw_utf8) * 8
        total_sent_bits = max(1, len(all_tx_bits))
        theoretical_bps = (
            self.cfg.baud_rate * 8.0
            if self.cfg.transmission_mode == "paralelo"
            else self.cfg.baud_rate
        )
        # Throughput efectivo acústico simulado (bits útiles / duración de audio enviado)
        audio_duration_s = total_sent_bits / max(1.0, theoretical_bps)
        effective_bps = useful_bits / max(1e-4, audio_duration_s)
        efficiency_pct = min(100.0, (useful_bits / total_sent_bits) * 100.0)

        self.sender_state = SenderState.DONE
        self.receiver_state = ReceiverState.COMPLETE
        success = received_text == text
        log(
            f"[FIN] Transmisión completada. Éxito={success}, BER={ber:.4f}, "
            f"Retransmisiones={retransmissions}."
        )

        return TransmissionResult(
            success=success,
            sent_text=text,
            received_text=received_text,
            sender_state=self.sender_state.value,
            receiver_state=self.receiver_state.value,
            error_message="" if success else "El mensaje recibido difiere del enviado (sin ARQ o detección).",
            frames_log=frames_log,
            arq_timeline=timeline,
            protocol_logs=logs,
            sent_bits=all_tx_bits,
            received_bits=all_rx_bits,
            hamming_summary=hamming_traces_total,
            detection_explanation=detection_expl,
            last_tx_waveform=last_tx_wave,
            last_rx_waveform=last_rx_wave,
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
