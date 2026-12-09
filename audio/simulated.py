"""
audio/simulated.py — Backend de audio simulado en memoria (sin hardware).
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa Dict, List desde typing.
from typing import Dict, List

# Importa np.
import numpy as np

# Importa AudioBackend desde audio.base.
from audio.base import AudioBackend
# Importa PerturbationConfig desde config.
from config import PerturbationConfig
# Importa SimulatedChannel desde phy.channel.
from phy.channel import SimulatedChannel


class SimulatedAudioBackend(AudioBackend):
    """Backend en memoria que pasa el audio por `SimulatedChannel`."""

    # Fija «name».
    name = "simulado"

    # Define «__init__», que agrupa este paso para reutilizarlo dentro del módulo.
    def __init__(
        self,
        sample_rate: int = 48000,
        perturb: PerturbationConfig | None = None,
        seed: int | None = None,
    ) -> None:
        # Fija las muestras de audio por segundo.
        self.sample_rate = sample_rate
        # Fija «perturb».
        self.perturb = perturb or PerturbationConfig()
        # Fija «channel» con el resultado de «SimulatedChannel».
        self.channel = SimulatedChannel(sample_rate=sample_rate, seed=seed)
        # Fija «_last_buffer» con el resultado de «zeros».
        self._last_buffer = np.zeros(0, dtype=np.float32)

    # Define «is_available», que agrupa este paso para reutilizarlo dentro del módulo.
    def is_available(self) -> bool:
        # Devuelve el valor calculado a quien invocó esta función.
        return True

    # Define «list_devices», que agrupa este paso para reutilizarlo dentro del módulo.
    def list_devices(self) -> List[Dict[str, object]]:
        # Devuelve el valor calculado a quien invocó esta función.
        return [{"id": 0, "name": "Canal Simulado en Memoria", "in": 1, "out": 1}]

    # Define «play», que agrupa este paso para reutilizarlo dentro del módulo.
    def play(self, samples: np.ndarray, sample_rate: int) -> None:
        # Fija «_last_buffer» con el resultado de «transmit».
        self._last_buffer = self.channel.transmit(samples, self.perturb)

    # Define «record», que agrupa este paso para reutilizarlo dentro del módulo.
    def record(self, duration_s: float, sample_rate: int) -> np.ndarray:
        # Fija «n» con el resultado de «max».
        n = max(1, int(round(duration_s * sample_rate)))
        # Comprueba si len(self._last_buffer) >= n.
        if len(self._last_buffer) >= n:
            # Devuelve «_last_buffer» a quien invocó esta función.
            return self._last_buffer[:n]
        # Fija «pad» con el resultado de «zeros».
        pad = np.zeros(n - len(self._last_buffer), dtype=np.float32)
        # Devuelve «concatenate» a quien invocó esta función.
        return np.concatenate([self._last_buffer, pad])

    # Define «play_and_record», que agrupa este paso para reutilizarlo dentro del módulo.
    def play_and_record(
        self, samples: np.ndarray, sample_rate: int, extra_listen_s: float = 0.1
    ) -> np.ndarray:
        # Fija «tx_rx» con el resultado de «transmit».
        tx_rx = self.channel.transmit(samples, self.perturb)
        # Fija «extra» con el resultado de «zeros».
        extra = np.zeros(int(round(extra_listen_s * sample_rate)), dtype=np.float32)
        # Devuelve «concatenate» a quien invocó esta función.
        return np.concatenate([tx_rx, extra])
