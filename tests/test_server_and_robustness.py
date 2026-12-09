"""
tests/test_server_and_robustness.py — Pruebas de integración API, robustez y exportación (Etapa 8).
"""

# Importa TestClient desde fastapi.testclient.
from fastapi.testclient import TestClient

# Importa create_app desde app.server.
from app.server import create_app


# Define «test_chat_entrypoints_and_laboratory», que verifica el resultado señalado en el nombre del caso.
def test_chat_entrypoints_and_laboratory():
    # Fija «client» con el resultado de «TestClient».
    client = TestClient(create_app(simulated_only=True))
    # Verifica el resultado esperado de este caso de prueba.
    assert client.get("/").text == client.get("/mobile").text
    # Verifica el resultado esperado de este caso de prueba.
    assert "Chat por sonido" in client.get("/").text
    # Fija «lab».
    lab = client.get("/lab").text
    # Verifica el resultado esperado de este caso de prueba.
    assert "Así viaja un mensaje" in lab
    # Verifica el resultado esperado de este caso de prueba.
    assert lab.count('data-step="') == 5
    # Verifica el resultado esperado de este caso de prueba.
    assert "1.1 · Componentes" in lab and "2.4 · Control de flujo" in lab
    # Procesa cada «asset» de el valor calculado.
    for asset in ("chat.js", "chat.css", "acoustic.js", "acoustic-link.js", "microphone-worklet.js", "lab.js", "lab.css", "lab-demo.js"):
        # Verifica el resultado esperado de este caso de prueba.
        assert client.get(f"/static/{asset}").status_code == 200
    # Verifica el resultado esperado de este caso de prueba.
    assert "javascript" in client.get("/sw.js").headers["content-type"]


# Define «test_api_status_and_role_swap», que verifica el resultado señalado en el nombre del caso.
def test_api_status_and_role_swap():
    # Fija «app» con el resultado de «create_app».
    app = create_app(simulated_only=True)
    # Fija «client» con el resultado de «TestClient».
    client = TestClient(app)

    # Fija «r» con el resultado de «get».
    r = client.get("/api/status")
    # Verifica el resultado esperado de este caso de prueba.
    assert r.status_code == 200
    # Verifica el resultado esperado de este caso de prueba.
    assert r.json()["config"]["role"] == "emisor"

    # Fija «r_swap» con el resultado de «post».
    r_swap = client.post("/api/role/swap", json={})
    # Verifica el resultado esperado de este caso de prueba.
    assert r_swap.status_code == 200
    # Verifica el resultado esperado de este caso de prueba.
    assert r_swap.json()["role"] == "receptor"

    # Fija «r_swap2» con el resultado de «post».
    r_swap2 = client.post("/api/role/swap", json={})
    # Verifica el resultado esperado de este caso de prueba.
    assert r_swap2.json()["role"] == "emisor"


# Define «test_api_config_validation_blocks_invalid_params», que verifica el resultado señalado en el nombre del caso.
def test_api_config_validation_blocks_invalid_params():
    # Fija «app» con el resultado de «create_app».
    app = create_app(simulated_only=True)
    # Fija «client» con el resultado de «TestClient».
    client = TestClient(app)

    # Frecuencia mayor a Nyquist
    r = client.post("/api/config", json={"sample_rate": 44100, "freq_1": 23500})
    # Verifica el resultado esperado de este caso de prueba.
    assert r.status_code == 400
    # Verifica el resultado esperado de este caso de prueba.
    assert "Nyquist" in r.json()["detail"]

    # Baudios en cero
    r2 = client.post("/api/config", json={"baud_rate": 0})
    # Verifica el resultado esperado de este caso de prueba.
    assert r2.status_code == 400


# Define «test_api_transmit_export_scenarios_and_mobile_route», que verifica el resultado señalado en el nombre del caso.
def test_api_transmit_export_scenarios_and_mobile_route():
    # Fija «app» con el resultado de «create_app».
    app = create_app(simulated_only=True)
    # Fija «client» con el resultado de «TestClient».
    client = TestClient(app)

    # Cambiar a banda audible y baud_rate alto para prueba rápida
    r_cfg = client.post("/api/config", json={"audible_mode": True, "baud_rate": 200})
    # Verifica el resultado esperado de este caso de prueba.
    assert r_cfg.status_code == 200

    # Mensaje vacío debe retornar success=False sin caerse
    r_empty = client.post("/api/transmit", json={"text": "", "backend": "simulado"})
    # Verifica el resultado esperado de este caso de prueba.
    assert r_empty.status_code == 200
    # Verifica el resultado esperado de este caso de prueba.
    assert r_empty.json()["success"] is False

    # Mensaje con acentos y emojis
    msg = "Transmisión UTF-8: áéíóú ñ 🚀📡"
    # Fija «r_ok» con el resultado de «post».
    r_ok = client.post("/api/transmit", json={"text": msg, "backend": "simulado"})
    # Verifica el resultado esperado de este caso de prueba.
    assert r_ok.status_code == 200
    # Fija los datos del paso actual con el resultado de «json».
    data = r_ok.json()
    # Verifica el resultado esperado de este caso de prueba.
    assert data["success"] is True
    # Verifica el resultado esperado de este caso de prueba.
    assert data["received_text"] == msg

    # Exportación CSV y PNG
    r_csv = client.get("/api/export/csv")
    # Verifica el resultado esperado de este caso de prueba.
    assert r_csv.status_code == 200
    # Verifica el resultado esperado de este caso de prueba.
    assert "METRICAS DE TRANSMISION" in r_csv.text

    # Fija «r_png» con el resultado de «get».
    r_png = client.get("/api/export/png")
    # Verifica el resultado esperado de este caso de prueba.
    assert r_png.status_code == 200
    # Verifica el resultado esperado de este caso de prueba.
    assert r_png.headers["content-type"] == "image/png"
    # Verifica el resultado esperado de este caso de prueba.
    assert len(r_png.content) > 1000

    # Calibración y ruta móvil
    r_cal = client.post("/api/calibrate?backend=simulado")
    # Verifica el resultado esperado de este caso de prueba.
    assert r_cal.status_code == 200
    # Verifica el resultado esperado de este caso de prueba.
    assert "recommended_band" in r_cal.json()

    # Fija «r_mob» con el resultado de «get».
    r_mob = client.get("/mobile")
    # Verifica el resultado esperado de este caso de prueba.
    assert r_mob.status_code == 200
    # Verifica el resultado esperado de este caso de prueba.
    assert "AstraComms" in r_mob.text
