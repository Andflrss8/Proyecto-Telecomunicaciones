"""
main.py — Punto de entrada único del proyecto de Telecomunicaciones.

Uso:
    python main.py                  # Inicia servidor web + panel de control
    python main.py --simulado       # Fuerza modo canal simulado (sin hardware)
    python main.py --https          # Inicia con HTTPS autofirmado (para micrófono en celulares)
    python main.py --port 8443
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa argparse.
import argparse
# Importa Path desde pathlib.
from pathlib import Path

# Importa uvicorn.
import uvicorn

# Importa ensure_self_signed_cert, get_local_ip desde app.certs.
from app.certs import ensure_self_signed_cert, get_local_ip
# Importa create_app desde app.server.
from app.server import create_app


# Define y lee las opciones que acepta la terminal.
def parse_args() -> argparse.Namespace:
    # Fija «parser» con el resultado de «ArgumentParser».
    parser = argparse.ArgumentParser(
        # Pasa el parámetro «description» a esta operación.
        description="Transmisión de texto por sonido ultrasónico (FSK + ARQ + Hamming)"
    )
    # Ejecuta «add_argument» en esta etapa.
    parser.add_argument(
        "--simulado",
        # Pasa el parámetro «action» a esta operación.
        action="store_true",
        # Pasa el parámetro «help» a esta operación.
        help="Usa exclusivamente el canal simulado en memoria (plan B sin hardware).",
    )
    # Ejecuta «add_argument» en esta etapa.
    parser.add_argument("--host", default="0.0.0.0", help="IP de escucha (default: 0.0.0.0)")
    # Ejecuta «add_argument» en esta etapa.
    parser.add_argument("--port", type=int, default=8000, help="Puerto HTTP/HTTPS (default: 8000)")
    # Ejecuta «add_argument» en esta etapa.
    parser.add_argument(
        "--https",
        # Pasa el parámetro «action» a esta operación.
        action="store_true",
        # Pasa el parámetro «help» a esta operación.
        help="Habilita TLS con certificado autofirmado para acceso a micrófono en celulares.",
    )
    # Devuelve «parse_args» a quien invocó esta función.
    return parser.parse_args()


# Interpreta la ejecución local y levanta el servidor con Uvicorn.
def main() -> None:
    # Fija «args» con el resultado de «parse_args».
    args = parse_args()
    # Fija «app» con el resultado de «create_app».
    app = create_app(simulated_only=args.simulado)

    # Prepara «ssl_kwargs» como colección vacía para acumular resultados.
    ssl_kwargs = {}
    # Fija «proto».
    proto = "http"
    # Comprueba si args.https.
    if args.https:
        # Fija «cert_path, key_path» con el resultado de «ensure_self_signed_cert».
        cert_path, key_path = ensure_self_signed_cert(Path(__file__).resolve().parent / "certs")
        # Fija «ssl_kwargs».
        ssl_kwargs = {"ssl_certfile": str(cert_path), "ssl_keyfile": str(key_path)}
        # Fija «proto».
        proto = "https"

    # Fija «local_ip» con el resultado de «get_local_ip».
    local_ip = get_local_ip()
    # Ejecuta «print» en esta etapa.
    print(f"\n[TELECOM-LAB] Panel de control listo en:")
    # Ejecuta «print» en esta etapa.
    print(f"  -> Local : {proto}://127.0.0.1:{args.port}")
    # Ejecuta «print» en esta etapa.
    print(f"  -> Móvil : {proto}://{local_ip}:{args.port}\n")

    # Ejecuta «run» en esta etapa.
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning", **ssl_kwargs)


# Comprueba si __name__ == '__main__'.
if __name__ == "__main__":
    # Ejecuta «main» en esta etapa.
    main()
