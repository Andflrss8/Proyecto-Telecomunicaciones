"""
audio/browser_bridge.py — Puente WebSocket para Dispositivos Móviles (Android / iOS).

Relación con la arquitectura del proyecto:
Permite que dos celulares abran la interfaz web (o la app Android WebView/APK),
capturen audio del micrófono con Web Audio API y reproduzcan las tramas FSK por
la bocina, enviando/recibiendo muestras PCM al servidor Python. Además soporta
el intercambio dinámico de rol (Emisor <-> Receptor) dentro de la misma app
para mantener la comunicación Half-Duplex.
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa asyncio.
import asyncio
# Importa dataclass, field desde dataclasses.
from dataclasses import dataclass, field
# Importa Any, Dict, List, Optional desde typing.
from typing import Any, Dict, List, Optional

# Importa np.
import numpy as np


@dataclass
class MobileClient:
    """Representa un dispositivo móvil/navegador conectado al puente."""

    # Fija «client_id».
    client_id: str
    # Fija «device_label».
    device_label: str
    # Fija «role».
    role: str = "receptor"  # "emisor" o "receptor"
    websocket: Any = None
    # Fija «rx_chunks» con el resultado de «field».
    rx_chunks: List[np.ndarray] = field(default_factory=list)


class BrowserBridgeManager:
    """Administra clientes móviles conectados y colas de audio PCM."""

    # Define «__init__», que agrupa este paso para reutilizarlo dentro del módulo.
    def __init__(self) -> None:
        # Prepara «clients» como colección vacía para acumular resultados.
        self.clients: Dict[str, MobileClient] = {}
        # Fija «_lock» con el resultado de «Lock».
        self._lock = asyncio.Lock()

    # Define «register», que agrupa este paso para reutilizarlo dentro del módulo.
    async def register(self, client_id: str, websocket: Any, label: str = "Móvil", role: str = "receptor") -> MobileClient:
        # Usa el recurso dentro del contexto que se ocupa de cerrarlo.
        async with self._lock:
            # Fija «client» con el resultado de «MobileClient».
            client = MobileClient(
                # Pasa el parámetro «client_id» a esta operación.
                client_id=client_id,
                # Pasa el parámetro «device_label» a esta operación.
                device_label=label,
                # Pasa el parámetro «role» a esta operación.
                role=role,
                # Pasa el parámetro «websocket» a esta operación.
                websocket=websocket,
            )
            # Fija «clients».
            self.clients[client_id] = client
            # Devuelve «client» a quien invocó esta función.
            return client

    # Define «unregister», que agrupa este paso para reutilizarlo dentro del módulo.
    async def unregister(self, client_id: str) -> None:
        # Usa el recurso dentro del contexto que se ocupa de cerrarlo.
        async with self._lock:
            # Ejecuta «pop» en esta etapa.
            self.clients.pop(client_id, None)

    # Define «set_role», que agrupa este paso para reutilizarlo dentro del módulo.
    async def set_role(self, client_id: str, role: str) -> Optional[MobileClient]:
        # Usa el recurso dentro del contexto que se ocupa de cerrarlo.
        async with self._lock:
            # Comprueba si client_id in self.clients.
            if client_id in self.clients:
                # Fija «role».
                self.clients[client_id].role = role
                # Devuelve «clients» a quien invocó esta función.
                return self.clients[client_id]
            # Devuelve el valor calculado a quien invocó esta función.
            return None

    async def swap_roles_half_duplex(self) -> List[Dict[str, str]]:
        """Intercambia el rol Emisor <-> Receptor de todos los clientes conectados."""
        # Prepara «updated» como colección vacía para acumular resultados.
        updated: List[Dict[str, str]] = []
        # Usa el recurso dentro del contexto que se ocupa de cerrarlo.
        async with self._lock:
            # Procesa cada «cid, client» de «items».
            for cid, client in self.clients.items():
                # Fija «role».
                client.role = "receptor" if client.role == "emisor" else "emisor"
                # Incorpora el resultado a «updated».
                updated.append({"client_id": cid, "role": client.role})
        # Devuelve «updated» a quien invocó esta función.
        return updated

    # Define «push_audio_chunk», que agrupa este paso para reutilizarlo dentro del módulo.
    def push_audio_chunk(self, client_id: str, pcm_float32: np.ndarray) -> None:
        # Fija «client» con el resultado de «get».
        client = self.clients.get(client_id)
        # Comprueba si client is not None.
        if client is not None:
            # Incorpora el resultado a «rx_chunks».
            client.rx_chunks.append(pcm_float32)
            # Limitar memoria a los últimos ~15 segundos a 48 kHz
            if len(client.rx_chunks) > 200:
                # Ejecuta «pop» en esta etapa.
                client.rx_chunks.pop(0)

    # Define «pop_recorded_audio», que agrupa este paso para reutilizarlo dentro del módulo.
    def pop_recorded_audio(self, client_id: str) -> np.ndarray:
        # Fija «client» con el resultado de «get».
        client = self.clients.get(client_id)
        # Comprueba si client is None or not client.rx_chunks.
        if client is None or not client.rx_chunks:
            # Devuelve «zeros» a quien invocó esta función.
            return np.zeros(0, dtype=np.float32)
        # Fija «audio» con el resultado de «concatenate».
        audio = np.concatenate(client.rx_chunks)
        # Ejecuta «clear» en esta etapa.
        client.rx_chunks.clear()
        # Devuelve «audio» a quien invocó esta función.
        return audio

    # Define «list_clients», que agrupa este paso para reutilizarlo dentro del módulo.
    def list_clients(self) -> List[Dict[str, str]]:
        # Devuelve el valor calculado a quien invocó esta función.
        return [
            {
                "client_id": c.client_id,
                "device_label": c.device_label,
                "role": c.role,
            }
            for c in self.clients.values()
        ]
