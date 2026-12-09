"""
audio/base.py — Interfaz abstracta y excepciones limpias para backends de audio.
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa ABC, abstractmethod desde abc.
from abc import ABC, abstractmethod
# Importa Dict, List desde typing.
from typing import Dict, List

# Importa np.
import numpy as np


class AudioBackendError(RuntimeError):
    """Error legible de hardware o permisos de audio (sin trazas crudas)."""


class AudioBackend(ABC):
    """Contrato común para todos los backends de captura y reproducción."""

    # Fija «name».
    name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """Indica si el backend está listo para operar."""

    @abstractmethod
    def list_devices(self) -> List[Dict[str, object]]:
        """Lista los dispositivos de entrada/salida disponibles."""

    @abstractmethod
    def play(self, samples: np.ndarray, sample_rate: int) -> None:
        """Reproduce un arreglo float32 [-1, 1] por la salida de audio."""

    @abstractmethod
    def record(self, duration_s: float, sample_rate: int) -> np.ndarray:
        """Captura audio durante `duration_s` segundos y retorna float32."""

    @abstractmethod
    def play_and_record(
        self, samples: np.ndarray, sample_rate: int, extra_listen_s: float = 0.25
    ) -> np.ndarray:
        """Reproduce y graba simultáneamente (útil para calibración y pruebas loopback)."""
