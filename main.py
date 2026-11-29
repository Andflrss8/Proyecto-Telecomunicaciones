"""
main.py — Punto de entrada único del proyecto de Telecomunicaciones.

Uso:
    python main.py                  # Inicia servidor web + panel de control
    python main.py --simulado       # Fuerza modo canal simulado (sin hardware)
    python main.py --https          # Inicia con HTTPS autofirmado (para micrófono en celulares)
    python main.py --port 8443
"""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from app.certs import ensure_self_signed_cert, get_local_ip
from app.server import create_app


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Transmisión de texto por sonido ultrasónico (FSK + ARQ + Hamming)"
    )
    parser.add_argument(
        "--simulado",
        action="store_true",
        help="Usa exclusivamente el canal simulado en memoria (plan B sin hardware).",
    )
    parser.add_argument("--host", default="0.0.0.0", help="IP de escucha (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="Puerto HTTP/HTTPS (default: 8000)")
    parser.add_argument(
        "--https",
        action="store_true",
        help="Habilita TLS con certificado autofirmado para acceso a micrófono en celulares.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    app = create_app(simulated_only=args.simulado)

    ssl_kwargs = {}
    proto = "http"
    if args.https:
        cert_path, key_path = ensure_self_signed_cert(Path(__file__).resolve().parent / "certs")
        ssl_kwargs = {"ssl_certfile": str(cert_path), "ssl_keyfile": str(key_path)}
        proto = "https"

    local_ip = get_local_ip()
    print(f"\n[TELECOM-LAB] Panel de control listo en:")
    print(f"  -> Local : {proto}://127.0.0.1:{args.port}")
    print(f"  -> Móvil : {proto}://{local_ip}:{args.port}\n")

    uvicorn.run(app, host=args.host, port=args.port, log_level="warning", **ssl_kwargs)


if __name__ == "__main__":
    main()
