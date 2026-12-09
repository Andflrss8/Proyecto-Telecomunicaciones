"""
tests/test_server_and_robustness.py — Pruebas de integración API, robustez y exportación (Etapa 8).
"""

from fastapi.testclient import TestClient

from app.server import create_app


def test_chat_entrypoints_and_laboratory():
    client = TestClient(create_app(simulated_only=True))
    assert client.get("/").text == client.get("/mobile").text
    assert "Chat por sonido" in client.get("/").text
    lab = client.get("/lab").text
    assert "Así viaja un mensaje" in lab
    assert lab.count('data-step="') == 5
    assert "1.1 · Componentes" in lab and "2.4 · Control de flujo" in lab
    for asset in ("chat.js", "chat.css", "acoustic.js", "acoustic-link.js", "microphone-worklet.js", "lab.js", "lab.css", "lab-demo.js"):
        assert client.get(f"/static/{asset}").status_code == 200
    assert "javascript" in client.get("/sw.js").headers["content-type"]


def test_api_status_and_role_swap():
    app = create_app(simulated_only=True)
    client = TestClient(app)

    r = client.get("/api/status")
    assert r.status_code == 200
    assert r.json()["config"]["role"] == "emisor"

    r_swap = client.post("/api/role/swap", json={})
    assert r_swap.status_code == 200
    assert r_swap.json()["role"] == "receptor"

    r_swap2 = client.post("/api/role/swap", json={})
    assert r_swap2.json()["role"] == "emisor"


def test_api_config_validation_blocks_invalid_params():
    app = create_app(simulated_only=True)
    client = TestClient(app)

    # Frecuencia mayor a Nyquist
    r = client.post("/api/config", json={"sample_rate": 44100, "freq_1": 23500})
    assert r.status_code == 400
    assert "Nyquist" in r.json()["detail"]

    # Baudios en cero
    r2 = client.post("/api/config", json={"baud_rate": 0})
    assert r2.status_code == 400


def test_api_transmit_export_scenarios_and_mobile_route():
    app = create_app(simulated_only=True)
    client = TestClient(app)

    # Cambiar a banda audible y baud_rate alto para prueba rápida
    r_cfg = client.post("/api/config", json={"audible_mode": True, "baud_rate": 200})
    assert r_cfg.status_code == 200

    # Mensaje vacío debe retornar success=False sin caerse
    r_empty = client.post("/api/transmit", json={"text": "", "backend": "simulado"})
    assert r_empty.status_code == 200
    assert r_empty.json()["success"] is False

    # Mensaje con acentos y emojis
    msg = "Transmisión UTF-8: áéíóú ñ 🚀📡"
    r_ok = client.post("/api/transmit", json={"text": msg, "backend": "simulado"})
    assert r_ok.status_code == 200
    data = r_ok.json()
    assert data["success"] is True
    assert data["received_text"] == msg

    # Exportación CSV y PNG
    r_csv = client.get("/api/export/csv")
    assert r_csv.status_code == 200
    assert "METRICAS DE TRANSMISION" in r_csv.text

    r_png = client.get("/api/export/png")
    assert r_png.status_code == 200
    assert r_png.headers["content-type"] == "image/png"
    assert len(r_png.content) > 1000

    # Calibración y ruta móvil
    r_cal = client.post("/api/calibrate?backend=simulado")
    assert r_cal.status_code == 200
    assert "recommended_band" in r_cal.json()

    r_mob = client.get("/mobile")
    assert r_mob.status_code == 200
    assert "AstraComms" in r_mob.text
