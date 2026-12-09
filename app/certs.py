"""
app/certs.py — Generación automática de certificado HTTPS autofirmado.

Los navegadores móviles (Chrome/Android, Safari/iOS) exigen contexto seguro (HTTPS)
para habilitar `navigator.mediaDevices.getUserMedia()` (acceso al micrófono).
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa datetime.
import datetime
# Importa ipaddress.
import ipaddress
# Importa socket.
import socket
# Importa Path desde pathlib.
from pathlib import Path
# Importa Tuple desde typing.
from typing import Tuple

# Importa x509 desde cryptography.
from cryptography import x509
# Importa hashes, serialization desde cryptography.hazmat.primitives.
from cryptography.hazmat.primitives import hashes, serialization
# Importa rsa desde cryptography.hazmat.primitives.asymmetric.
from cryptography.hazmat.primitives.asymmetric import rsa
# Importa NameOID desde cryptography.x509.oid.
from cryptography.x509.oid import NameOID


def get_local_ip() -> str:
    """Obtiene la IP local en la red LAN para incluirla en el certificado."""
    # Ejecuta el paso con manejo de errores o limpieza al terminar.
    try:
        # Fija «s» con el resultado de «socket».
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # Ejecuta «connect» en esta etapa.
        s.connect(("8.8.8.8", 80))
        # Fija «ip» con la parte indicada de «getsockname».
        ip = s.getsockname()[0]
        # Ejecuta «close» en esta etapa.
        s.close()
        # Devuelve «ip» a quien invocó esta función.
        return ip
    # Recupera el control si se produce «Exception».
    except Exception:
        # Devuelve el valor calculado a quien invocó esta función.
        return "127.0.0.1"


def ensure_self_signed_cert(cert_dir: Path) -> Tuple[Path, Path]:
    """
    Crea `cert.pem` y `key.pem` en `cert_dir` si no existen aún.
    Retorna (ruta_cert, ruta_key).
    """
    # Ejecuta «mkdir» en esta etapa.
    cert_dir.mkdir(parents=True, exist_ok=True)
    # Fija «cert_path».
    cert_path = cert_dir / "cert.pem"
    # Fija «key_path».
    key_path = cert_dir / "key.pem"

    # Comprueba si cert_path.exists() and key_path.exists().
    if cert_path.exists() and key_path.exists():
        # Devuelve «cert_path, key_path» a quien invocó esta función.
        return cert_path, key_path

    # Fija «key» con el resultado de «generate_private_key».
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    # Fija «subject» con el resultado de «Name».
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "MX"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Telecomunicaciones Lab"),
            x509.NameAttribute(NameOID.COMMON_NAME, "telecom-ultrasonido.local"),
        ]
    )

    # Fija «local_ip» con el resultado de «get_local_ip».
    local_ip = get_local_ip()
    # Fija «san_list».
    san_list = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    # Ejecuta el paso con manejo de errores o limpieza al terminar.
    try:
        # Incorpora el resultado a «san_list».
        san_list.append(x509.IPAddress(ipaddress.ip_address(local_ip)))
    # Recupera el control si se produce «ValueError».
    except ValueError:
        pass

    # Fija «now» con el resultado de «now».
    now = datetime.datetime.now(datetime.timezone.utc)
    # Fija «cert» con el resultado de «sign».
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(san_list), critical=False)
        .sign(key, hashes.SHA256())
    )

    # Ejecuta «write_bytes» en esta etapa.
    key_path.write_bytes(
        key.private_bytes(
            # Pasa el parámetro «encoding» a esta operación.
            encoding=serialization.Encoding.PEM,
            # Pasa el parámetro «format» a esta operación.
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            # Pasa el parámetro «encryption_algorithm» a esta operación.
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    # Ejecuta «write_bytes» en esta etapa.
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    # Devuelve «cert_path, key_path» a quien invocó esta función.
    return cert_path, key_path
