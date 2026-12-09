"""ASGI entrypoint for the hosted application."""

# Importa os.
import os
# Importa Path desde pathlib.
from pathlib import Path
# Importa gettempdir desde tempfile.
from tempfile import gettempdir

# Ejecuta «setdefault» en esta etapa.
os.environ.setdefault("MPLCONFIGDIR", str(Path(gettempdir()) / "astracomms-matplotlib"))

# Importa create_app desde app.server.
from app.server import create_app

# Fija «app» con el resultado de «create_app».
app = create_app(simulated_only=True)
