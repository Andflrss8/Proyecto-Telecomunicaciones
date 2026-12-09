"""
viz/plots.py — Gráficas de osciloscopio (matplotlib) y exportación CSV/PNG.
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa csv.
import csv
# Importa io.
import io
# Importa Dict, List desde typing.
from typing import Dict, List

# Importa matplotlib.
import matplotlib
# Ejecuta «use» en esta etapa.
matplotlib.use("Agg")
# Importa plt.
import matplotlib.pyplot as plt
# Importa np.
import numpy as np

# Importa compute_fft desde phy.fsk.
from phy.fsk import compute_fft

# Fija «BG_COLOR».
BG_COLOR = "#14110F"
# Fija «PANEL_COLOR».
PANEL_COLOR = "#1B1714"
# Fija «GRID_COLOR».
GRID_COLOR = "#302922"
# Fija «TEXT_COLOR».
TEXT_COLOR = "#EDE6D6"
# Fija «AMBER».
AMBER = "#FFB000"
# Fija «TEAL».
TEAL = "#3DD6C6"
# Fija «RED».
RED = "#D8553B"


# Define «_apply_oscilloscope_style», que agrupa este paso para reutilizarlo dentro del módulo.
def _apply_oscilloscope_style(ax: plt.Axes, title: str, xlabel: str, ylabel: str) -> None:
    # Ejecuta «set_facecolor» en esta etapa.
    ax.set_facecolor(PANEL_COLOR)
    # Ejecuta «grid» en esta etapa.
    ax.grid(True, color=GRID_COLOR, linestyle="--", linewidth=0.7, alpha=0.9)
    # Ejecuta «set_title» en esta etapa.
    ax.set_title(title.upper(), color=AMBER, fontsize=10, fontweight="bold", loc="left")
    # Ejecuta «set_xlabel» en esta etapa.
    ax.set_xlabel(xlabel, color=TEXT_COLOR, fontsize=8)
    # Ejecuta «set_ylabel» en esta etapa.
    ax.set_ylabel(ylabel, color=TEXT_COLOR, fontsize=8)
    # Ejecuta «tick_params» en esta etapa.
    ax.tick_params(colors=TEXT_COLOR, labelsize=8)
    # Procesa cada «spine» de «values».
    for spine in ax.spines.values():
        # Ejecuta «set_color» en esta etapa.
        spine.set_color(GRID_COLOR)
        # Ejecuta «set_linewidth» en esta etapa.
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
    # Fija «rows».
    rows = 2 if ber_sweep else 1
    # Fija «fig, axes» con el resultado de «subplots».
    fig, axes = plt.subplots(rows, 2, figsize=(13, 4.5 * rows), facecolor=BG_COLOR)
    # Fija «axes_flat» con el resultado de «reshape».
    axes_flat = np.array(axes).reshape(-1)

    # Fija «tx_arr».
    tx_arr = np.array(tx_wave, dtype=np.float32) if tx_wave else np.zeros(256, dtype=np.float32)
    # Fija «rx_arr».
    rx_arr = np.array(rx_wave, dtype=np.float32) if rx_wave else np.zeros(256, dtype=np.float32)
    # Fija «t_ms».
    t_ms = np.arange(len(tx_arr)) / float(sample_rate) * 1000.0

    # 1. Dominio del tiempo
    ax0 = axes_flat[0]
    # Ejecuta «_apply_oscilloscope_style» en esta etapa.
    _apply_oscilloscope_style(ax0, "Forma de Onda (TX vs RX)", "Tiempo (ms)", "Amplitud")
    # Ejecuta «plot» en esta etapa.
    ax0.plot(t_ms, tx_arr, color=AMBER, linewidth=1.0, label="TX", alpha=0.9)
    # Ejecuta «plot» en esta etapa.
    ax0.plot(
        np.arange(len(rx_arr)) / float(sample_rate) * 1000.0,
        rx_arr,
        # Pasa el parámetro «color» a esta operación.
        color=TEAL,
        # Pasa el parámetro «linewidth» a esta operación.
        linewidth=0.9,
        # Pasa el parámetro «label» a esta operación.
        label="RX",
        # Pasa el parámetro «alpha» a esta operación.
        alpha=0.8,
    )
    # Ejecuta «legend» en esta etapa.
    ax0.legend(facecolor=BG_COLOR, edgecolor=GRID_COLOR, labelcolor=TEXT_COLOR, fontsize=8)

    # 2. Espectro FFT
    ax1 = axes_flat[1]
    # Ejecuta «_apply_oscilloscope_style» en esta etapa.
    _apply_oscilloscope_style(ax1, "Espectro FFT (RX)", "Frecuencia (Hz)", "Magnitud (dB)")
    # Fija «freqs, mag_db» con el resultado de «compute_fft».
    freqs, mag_db = compute_fft(rx_arr, sample_rate)
    # Comprueba si len(freqs) > 0.
    if len(freqs) > 0:
        # Ejecuta «plot» en esta etapa.
        ax1.plot(freqs, mag_db, color=AMBER, linewidth=1.0)
        # Ejecuta «set_xlim» en esta etapa.
        ax1.set_xlim(0, min(24000, sample_rate / 2))

    # 3 y 4 si hay sweep comparativo
    if ber_sweep and len(axes_flat) >= 4:
        # Fija «ax2» con la parte indicada de «axes_flat».
        ax2 = axes_flat[2]
        # Ejecuta «_apply_oscilloscope_style» en esta etapa.
        _apply_oscilloscope_style(ax2, "Espectrograma (RX)", "Tiempo (s)", "Frecuencia (Hz)")
        # Comprueba si len(rx_arr) >= 256.
        if len(rx_arr) >= 256:
            # Ejecuta «specgram» en esta etapa.
            ax2.specgram(rx_arr, NFFT=256, Fs=sample_rate, noverlap=128, cmap="inferno")
            # Ejecuta «set_ylim» en esta etapa.
            ax2.set_ylim(0, min(24000, sample_rate / 2))

        # Fija «ax3» con la parte indicada de «axes_flat».
        ax3 = axes_flat[3]
        # Ejecuta «_apply_oscilloscope_style» en esta etapa.
        _apply_oscilloscope_style(ax3, "Comparativa BER vs SNR", "SNR (dB)", "BER")
        # Fija «palette».
        palette = [RED, TEAL, AMBER]
        # Procesa cada «idx, label, pts» de «enumerate».
        for idx, (label, pts) in enumerate(ber_sweep.get("series", {}).items()):
            # Fija «snrs».
            snrs = [p["snr_db"] for p in pts]
            # Fija «bers».
            bers = [p["ber"] for p in pts]
            # Ejecuta «plot» en esta etapa.
            ax3.plot(snrs, bers, marker="o", linewidth=1.5, color=palette[idx % len(palette)], label=label)
        # Ejecuta «legend» en esta etapa.
        ax3.legend(facecolor=BG_COLOR, edgecolor=GRID_COLOR, labelcolor=TEXT_COLOR, fontsize=7)

    # Ejecuta «tight_layout» en esta etapa.
    plt.tight_layout(pad=1.6)
    # Fija «buf» con el resultado de «BytesIO».
    buf = io.BytesIO()
    # Ejecuta «savefig» en esta etapa.
    fig.savefig(buf, format="png", dpi=140, facecolor=BG_COLOR)
    # Ejecuta «close» en esta etapa.
    plt.close(fig)
    # Devuelve «getvalue» a quien invocó esta función.
    return buf.getvalue()


def export_frames_csv(frames_log: List[Dict[str, object]], metrics: Dict[str, float]) -> str:
    """Exporta la tabla de tramas y las métricas resumen en formato CSV."""
    # Fija «output» con el resultado de «StringIO».
    output = io.StringIO()
    # Fija «writer» con el resultado de «writer».
    writer = csv.writer(output)
    # Ejecuta «writerow» en esta etapa.
    writer.writerow(["# METRICAS DE TRANSMISION"])
    # Procesa cada «k, v» de «items».
    for k, v in metrics.items():
        # Ejecuta «writerow» en esta etapa.
        writer.writerow([k, v])
    # Ejecuta «writerow» en esta etapa.
    writer.writerow([])
    # Ejecuta «writerow» en esta etapa.
    writer.writerow(["index", "seq", "type", "payload_preview", "check_calc", "check_rx", "status", "hamming_corrected"])
    # Procesa cada «row» de «frames_log».
    for row in frames_log:
        # Ejecuta «writerow» en esta etapa.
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
    # Devuelve «getvalue» a quien invocó esta función.
    return output.getvalue()
