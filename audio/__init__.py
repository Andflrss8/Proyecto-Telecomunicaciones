"""
Paquete audio — Backends Intercambiables de Entrada/Salida de Audio.

Permite que el núcleo DSP/ARQ funcione sin cambios sobre:
- Canal simulado en memoria (sin hardware).
- Tarjeta de sonido local en PC (`sounddevice`).
- Puente WebSocket HTTPS para micrófono y bocina de celulares Android/iOS.
"""
