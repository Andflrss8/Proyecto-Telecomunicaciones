"""
audio/simulated.py — Backend de audio simulado en memoria (sin hardware).
"""

from __future__ import annotations

from typing import Dict, List

import numpy as np

from audio.base import AudioBackend
from config import PerturbationConfig
from phy.channel import SimulatedChannel


class SimulatedAudioBackend(AudioBackend):
    """Backend en memoria que pasa el audio por `SimulatedChannel`."""

    name = "simulado"

    def __init__(
        self,
        sample_rate: int = 48000,
        perturb: PerturbationConfig | None = None,
        seed: int | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.perturb = perturb or PerturbationConfig()
        self.channel = SimulatedChannel(sample_rate=sample_rate, seed=seed)
        self._last_buffer = np.zeros(0, dtype=np.float32)

    def is_available(self) -> bool:
        return True

    def list_devices(self) -> List[Dict[str, object]]:
        return [{"id": 0, "name": "Canal Simulado en Memoria", "in": 1, "out": 1}]

    def play(self, samples: np.ndarray, sample_rate: int) -> None:
        self._last_buffer = self.channel.transmit(samples, self.perturb)

    def record(self, duration_s: float, sample_rate: int) -> np.ndarray:
        n = max(1, int(round(duration_s * sample_rate)))
        if len(self._last_buffer) >= n:
            return self._last_buffer[:n]
        pad = np.zeros(n - len(self._last_buffer), dtype=np.float32)
        return np.concatenate([self._last_buffer, pad])

    def play_and_record(
        self, samples: np.ndarray, sample_rate: int, extra_listen_s: float = 0.1
    ) -> np.ndarray:
        tx_rx = self.channel.transmit(samples, self.perturb)
        extra = np.zeros(int(round(extra_listen_s * sample_rate)), dtype=np.float32)
        return np.concatenate([tx_rx, extra])
