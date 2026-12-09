"""
audio/sounddevice_backend.py — Backend de audio local en PC mediante `sounddevice`.

Maneja de forma segura la ausencia de micrófono/bocina, permisos denegados o
desconexión de hardware a mitad de transmisión.
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa Dict, List desde typing.
from typing import Dict, List

# Importa np.
import numpy as np

# Importa AudioBackend, AudioBackendError desde audio.base.
from audio.base import AudioBackend, AudioBackendError

# Ejecuta el paso con manejo de errores o limpieza al terminar.
try:
    # Importa sd.
    import sounddevice as sd
# Recupera el control si se produce «Exception».
except Exception:  # pragma: no cover
    sd = None


class SoundDeviceBackend(AudioBackend):
    """Captura y reproducción real mediante tarjeta de sonido del equipo."""

    # Fija «name».
    name = "sounddevice"

    # Define «is_available», que agrupa este paso para reutilizarlo dentro del módulo.
    def is_available(self) -> bool:
        # Comprueba si sd is None.
        if sd is None:
            # Devuelve el valor calculado a quien invocó esta función.
            return False
        # Ejecuta el paso con manejo de errores o limpieza al terminar.
        try:
            # Fija «devices» con el resultado de «query_devices».
            devices = sd.query_devices()
            # Devuelve el valor calculado a quien invocó esta función.
            return len(devices) > 0
        # Recupera el control si se produce «Exception».
        except Exception:
            # Devuelve el valor calculado a quien invocó esta función.
            return False

    # Define «list_devices», que agrupa este paso para reutilizarlo dentro del módulo.
    def list_devices(self) -> List[Dict[str, object]]:
        # Comprueba si sd is None.
        if sd is None:
            # Devuelve el valor calculado a quien invocó esta función.
            return []
        # Ejecuta el paso con manejo de errores o limpieza al terminar.
        try:
            # Fija «devs» con el resultado de «query_devices».
            devs = sd.query_devices()
            # Prepara la salida acumulada como colección vacía para acumular resultados.
            out = []
            # Procesa cada «idx, d» de «enumerate».
            for idx, d in enumerate(devs):
                # Incorpora el resultado a la salida acumulada.
                out.append(
                    {
                        "id": idx,
                        "name": d.get("name", f"Dispositivo {idx}"),
                        "in": int(d.get("max_input_channels", 0)),
                        "out": int(d.get("max_output_channels", 0)),
                    }
                )
            # Devuelve la salida acumulada a quien invocó esta función.
            return out
        # Recupera el control si se produce «Exception».
        except Exception as exc:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise AudioBackendError(
                f"No se pudieron consultar los dispositivos de audio: {exc}"
            ) from exc

    # Define «play», que agrupa este paso para reutilizarlo dentro del módulo.
    def play(self, samples: np.ndarray, sample_rate: int) -> None:
        # Comprueba si sd is None.
        if sd is None:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise AudioBackendError("La librería `sounddevice` no está disponible.")
        # Ejecuta el paso con manejo de errores o limpieza al terminar.
        try:
            # Ejecuta «play» en esta etapa.
            sd.play(samples.astype(np.float32), samplerate=sample_rate, blocking=True)
        # Recupera el control si se produce «Exception».
        except Exception as exc:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise AudioBackendError(
                f"Error al reproducir audio (verifica bocinas o permisos): {exc}"
            ) from exc

    # Define «record», que agrupa este paso para reutilizarlo dentro del módulo.
    def record(self, duration_s: float, sample_rate: int) -> np.ndarray:
        # Comprueba si sd is None.
        if sd is None:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise AudioBackendError("La librería `sounddevice` no está disponible.")
        # Fija «n» con el resultado de «max».
        n = max(1, int(round(duration_s * sample_rate)))
        # Ejecuta el paso con manejo de errores o limpieza al terminar.
        try:
            # Fija «rec» con el resultado de «rec».
            rec = sd.rec(n, samplerate=sample_rate, channels=1, dtype="float32", blocking=True)
            # Devuelve «reshape» a quien invocó esta función.
            return rec.reshape(-1)
        # Recupera el control si se produce «Exception».
        except Exception as exc:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise AudioBackendError(
                f"Error al grabar del micrófono (verifica permisos o conexión): {exc}"
            ) from exc

    # Define «play_and_record», que agrupa este paso para reutilizarlo dentro del módulo.
    def play_and_record(
        self, samples: np.ndarray, sample_rate: int, extra_listen_s: float = 0.15
    ) -> np.ndarray:
        # Comprueba si sd is None.
        if sd is None:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise AudioBackendError("La librería `sounddevice` no está disponible.")
        # Fija «pad» con el resultado de «zeros».
        pad = np.zeros(int(round(extra_listen_s * sample_rate)), dtype=np.float32)
        # Fija la señal de salida con el resultado de «concatenate».
        tx = np.concatenate([samples.astype(np.float32), pad])
        # Ejecuta el paso con manejo de errores o limpieza al terminar.
        try:
            # Fija «rec» con el resultado de «playrec».
            rec = sd.playrec(tx.reshape(-1, 1), samplerate=sample_rate, channels=1, dtype="float32", blocking=True)
            # Devuelve «reshape» a quien invocó esta función.
            return rec.reshape(-1)
        # Recupera el control si se produce «Exception».
        except Exception as exc:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise AudioBackendError(
                f"Error en reproducción/grabación simultánea: {exc}"
            ) from exc
