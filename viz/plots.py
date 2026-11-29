"""
viz/plots.py — Gráficas de osciloscopio (matplotlib) y exportación CSV/PNG.
"""

from __future__ import annotations

import csv
import io
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from phy.fsk import compute_fft

BG_COLOR = "#14110F"
PANEL_COLOR = "#1B1714"
GRID_COLOR = "#302922"
TEXT_COLOR = "#EDE6D6"
AMBER = "#FFB000"
TEAL = "#3DD6C6"
RED = "#D8553B"


def _apply_oscilloscope_style(ax: plt.Axes, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_facecolor(PANEL_COLOR)
    ax.grid(True, color=GRID_COLOR, linestyle="--", linewidth=0.7, alpha=0.9)
    ax.set_title(title.upper(), color=AMBER, fontsize=10, fontweight="bold", loc="left")
    ax.set_xlabel(xlabel, color=TEXT_COLOR, fontsize=8)
    ax.set_ylabel(ylabel, color=TEXT_COLOR, fontsize=8)
    ax.tick_params(colors=TEXT_COLOR, labelsize=8)
    for spine in ax.spines.values():
        spine.set_color(GRID_COLOR)
        spine.set_linewidth(1.0)


def export_result_png(
    tx_wave: List[float],
    rx_wave: List[float],
    sample_rate: int,
    ber_sweep: Dict[str, object] | None = None,
) -> bytes:
    """
    Genera un PNG compuesto estilo instrumento de laboratorio con:
    1. Forma de onda TX vs RX
    2. Espectro FFT
    3. Espectrograma de la señal recibida
    4. Curva comparativa BER vs SNR (si está disponible)
    """
    rows = 2 if ber_sweep else 1
    fig, axes = plt.subplots(rows, 2, figsize=(13, 4.5 * rows), facecolor=BG_COLOR)
    axes_flat = np.array(axes).reshape(-1)

    tx_arr = np.array(tx_wave, dtype=np.float32) if tx_wave else np.zeros(256, dtype=np.float32)
    rx_arr = np.array(rx_wave, dtype=np.float32) if rx_wave else np.zeros(256, dtype=np.float32)
    t_ms = np.arange(len(tx_arr)) / float(sample_rate) * 1000.0

    # 1. Dominio del tiempo
    ax0 = axes_flat[0]
    _apply_oscilloscope_style(ax0, "Forma de Onda (TX vs RX)", "Tiempo (ms)", "Amplitud")
    ax0.plot(t_ms, tx_arr, color=AMBER, linewidth=1.0, label="TX", alpha=0.9)
    ax0.plot(
        np.arange(len(rx_arr)) / float(sample_rate) * 1000.0,
        rx_arr,
        color=TEAL,
        linewidth=0.9,
        label="RX",
        alpha=0.8,
    )
    ax0.legend(facecolor=BG_COLOR, edgecolor=GRID_COLOR, labelcolor=TEXT_COLOR, fontsize=8)

    # 2. Espectro FFT
    ax1 = axes_flat[1]
    _apply_oscilloscope_style(ax1, "Espectro FFT (RX)", "Frecuencia (Hz)", "Magnitud (dB)")
    freqs, mag_db = compute_fft(rx_arr, sample_rate)
    if len(freqs) > 0:
        ax1.plot(freqs, mag_db, color=AMBER, linewidth=1.0)
        ax1.set_xlim(0, min(24000, sample_rate / 2))

    # 3 y 4 si hay sweep comparativo
    if ber_sweep and len(axes_flat) >= 4:
        ax2 = axes_flat[2]
        _apply_oscilloscope_style(ax2, "Espectrograma (RX)", "Tiempo (s)", "Frecuencia (Hz)")
        if len(rx_arr) >= 256:
            ax2.specgram(rx_arr, NFFT=256, Fs=sample_rate, noverlap=128, cmap="inferno")
            ax2.set_ylim(0, min(24000, sample_rate / 2))

        ax3 = axes_flat[3]
        _apply_oscilloscope_style(ax3, "Comparativa BER vs SNR", "SNR (dB)", "BER")
        palette = [RED, TEAL, AMBER]
        for idx, (label, pts) in enumerate(ber_sweep.get("series", {}).items()):
            snrs = [p["snr_db"] for p in pts]
            bers = [p["ber"] for p in pts]
            ax3.plot(snrs, bers, marker="o", linewidth=1.5, color=palette[idx % len(palette)], label=label)
        ax3.legend(facecolor=BG_COLOR, edgecolor=GRID_COLOR, labelcolor=TEXT_COLOR, fontsize=7)

    plt.tight_layout(pad=1.6)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=140, facecolor=BG_COLOR)
    plt.close(fig)
    return buf.getvalue()


def export_frames_csv(frames_log: List[Dict[str, object]], metrics: Dict[str, float]) -> str:
    """Exporta la tabla de tramas y las métricas resumen en formato CSV."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["# METRICAS DE TRANSMISION"])
    for k, v in metrics.items():
        writer.writerow([k, v])
    writer.writerow([])
    writer.writerow(["index", "seq", "type", "payload_preview", "check_calc", "check_rx", "status", "hamming_corrected"])
    for row in frames_log:
        writer.writerow(
            [
                row.get("index", ""),
                row.get("seq", ""),
                row.get("type", ""),
                row.get("payload_preview", ""),
                row.get("check_calc", ""),
                row.get("check_rx", ""),
                row.get("status", ""),
                row.get("hamming_corrected", 0),
            ]
        )
    return output.getvalue()
