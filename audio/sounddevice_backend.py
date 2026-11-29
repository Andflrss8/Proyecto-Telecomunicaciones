"""
audio/sounddevice_backend.py — Backend de audio local en PC mediante `sounddevice`.

Maneja de forma segura la ausencia de micrófono/bocina, permisos denegados o
desconexión de hardware a mitad de transmisión.
"""

from __future__ import annotations

from typing import Dict, List

import numpy as np

from audio.base import AudioBackend, AudioBackendError

try:
    import sounddevice as sd
except Exception:  # pragma: no cover
    sd = None


class SoundDeviceBackend(AudioBackend):
    """Captura y reproducción real mediante tarjeta de sonido del equipo."""

    name = "sounddevice"

    def is_available(self) -> bool:
        if sd is None:
            return False
        try:
            devices = sd.query_devices()
            return len(devices) > 0
        except Exception:
            return False

    def list_devices(self) -> List[Dict[str, object]]:
        if sd is None:
            return []
        try:
            devs = sd.query_devices()
            out = []
            for idx, d in enumerate(devs):
                out.append(
                    {
                        "id": idx,
                        "name": d.get("name", f"Dispositivo {idx}"),
                        "in": int(d.get("max_input_channels", 0)),
                        "out": int(d.get("max_output_channels", 0)),
                    }
                )
            return out
        except Exception as exc:
            raise AudioBackendError(
                f"No se pudieron consultar los dispositivos de audio: {exc}"
            ) from exc

    def play(self, samples: np.ndarray, sample_rate: int) -> None:
        if sd is None:
            raise AudioBackendError("La librería `sounddevice` no está disponible.")
        try:
            sd.play(samples.astype(np.float32), samplerate=sample_rate, blocking=True)
        except Exception as exc:
            raise AudioBackendError(
                f"Error al reproducir audio (verifica bocinas o permisos): {exc}"
            ) from exc

    def record(self, duration_s: float, sample_rate: int) -> np.ndarray:
        if sd is None:
            raise AudioBackendError("La librería `sounddevice` no está disponible.")
        n = max(1, int(round(duration_s * sample_rate)))
        try:
            rec = sd.rec(n, samplerate=sample_rate, channels=1, dtype="float32", blocking=True)
            return rec.reshape(-1)
        except Exception as exc:
            raise AudioBackendError(
                f"Error al grabar del micrófono (verifica permisos o conexión): {exc}"
            ) from exc

    def play_and_record(
        self, samples: np.ndarray, sample_rate: int, extra_listen_s: float = 0.15
    ) -> np.ndarray:
        if sd is None:
            raise AudioBackendError("La librería `sounddevice` no está disponible.")
        pad = np.zeros(int(round(extra_listen_s * sample_rate)), dtype=np.float32)
        tx = np.concatenate([samples.astype(np.float32), pad])
        try:
            rec = sd.playrec(tx.reshape(-1, 1), samplerate=sample_rate, channels=1, dtype="float32", blocking=True)
            return rec.reshape(-1)
        except Exception as exc:
            raise AudioBackendError(
                f"Error en reproducción/grabación simultánea: {exc}"
            ) from exc
