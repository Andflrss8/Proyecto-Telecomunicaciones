"""
audio/browser_bridge.py — Puente WebSocket para Dispositivos Móviles (Android / iOS).

Relación con la arquitectura del proyecto:
Permite que dos celulares abran la interfaz web (o la app Android WebView/APK),
capturen audio del micrófono con Web Audio API y reproduzcan las tramas FSK por
la bocina, enviando/recibiendo muestras PCM al servidor Python. Además soporta
el intercambio dinámico de rol (Emisor <-> Receptor) dentro de la misma app
para mantener la comunicación Half-Duplex.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np


@dataclass
class MobileClient:
    """Representa un dispositivo móvil/navegador conectado al puente."""

    client_id: str
    device_label: str
    role: str = "receptor"  # "emisor" o "receptor"
    websocket: Any = None
    rx_chunks: List[np.ndarray] = field(default_factory=list)


class BrowserBridgeManager:
    """Administra clientes móviles conectados y colas de audio PCM."""

    def __init__(self) -> None:
        self.clients: Dict[str, MobileClient] = {}
        self._lock = asyncio.Lock()

    async def register(self, client_id: str, websocket: Any, label: str = "Móvil", role: str = "receptor") -> MobileClient:
        async with self._lock:
            client = MobileClient(
                client_id=client_id,
                device_label=label,
                role=role,
                websocket=websocket,
            )
            self.clients[client_id] = client
            return client

    async def unregister(self, client_id: str) -> None:
        async with self._lock:
            self.clients.pop(client_id, None)

    async def set_role(self, client_id: str, role: str) -> Optional[MobileClient]:
        async with self._lock:
            if client_id in self.clients:
                self.clients[client_id].role = role
                return self.clients[client_id]
            return None

    async def swap_roles_half_duplex(self) -> List[Dict[str, str]]:
        """Intercambia el rol Emisor <-> Receptor de todos los clientes conectados."""
        updated: List[Dict[str, str]] = []
        async with self._lock:
            for cid, client in self.clients.items():
                client.role = "receptor" if client.role == "emisor" else "emisor"
                updated.append({"client_id": cid, "role": client.role})
        return updated

    def push_audio_chunk(self, client_id: str, pcm_float32: np.ndarray) -> None:
        client = self.clients.get(client_id)
        if client is not None:
            client.rx_chunks.append(pcm_float32)
            # Limitar memoria a los últimos ~15 segundos a 48 kHz
            if len(client.rx_chunks) > 200:
                client.rx_chunks.pop(0)

    def pop_recorded_audio(self, client_id: str) -> np.ndarray:
        client = self.clients.get(client_id)
        if client is None or not client.rx_chunks:
            return np.zeros(0, dtype=np.float32)
        audio = np.concatenate(client.rx_chunks)
        client.rx_chunks.clear()
        return audio

    def list_clients(self) -> List[Dict[str, str]]:
        return [
            {
                "client_id": c.client_id,
                "device_label": c.device_label,
                "role": c.role,
            }
            for c in self.clients.values()
        ]
