"""ASGI entrypoint for the hosted application."""

import os
from pathlib import Path
from tempfile import gettempdir

os.environ.setdefault("MPLCONFIGDIR", str(Path(gettempdir()) / "astracomms-matplotlib"))

from app.server import create_app

app = create_app(simulated_only=True)
