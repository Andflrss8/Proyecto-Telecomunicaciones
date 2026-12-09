"""
app/server.py — Servidor FastAPI, API de Control y Puente WebSocket Móvil.

Expone el panel de control osciloscopio, la vista móvil (con intercambio de rol
Emisor/Receptor para Half-Duplex), los escenarios de prueba, la calibración de
banda, el barrido BER vs SNR y la exportación CSV/PNG.
"""

# Importa annotations desde __future__.
from __future__ import annotations

# Importa json.
import json
# Importa logging.
import logging
# Importa os.
import os
# Importa Path desde pathlib.
from pathlib import Path
# Importa Any, Dict, List, Optional desde typing.
from typing import Any, Dict, List, Optional

# Importa np.
import numpy as np
# Importa FastAPI, HTTPException, WebSocket, WebSocketDisconnect desde fastapi.
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
# Importa HTMLResponse, JSONResponse, Response desde fastapi.responses.
from fastapi.responses import HTMLResponse, JSONResponse, Response
# Importa StaticFiles desde fastapi.staticfiles.
from fastapi.staticfiles import StaticFiles
# Importa BaseModel desde pydantic.
from pydantic import BaseModel

# Importa BrowserBridgeManager desde audio.browser_bridge.
from audio.browser_bridge import BrowserBridgeManager
# Importa SimulatedAudioBackend desde audio.simulated.
from audio.simulated import SimulatedAudioBackend
# Importa SoundDeviceBackend desde audio.sounddevice_backend.
from audio.sounddevice_backend import SoundDeviceBackend
# Importa ConfigValidationError, PerturbationConfig, TelecomConfig desde config.
from config import ConfigValidationError, PerturbationConfig, TelecomConfig
# Importa ARQSession, TransmissionResult desde link.arq.
from link.arq import ARQSession, TransmissionResult
# Importa analyze_calibration_response, generate_calibration_sweep, run_ber_vs_snr_sweep desde phy.calibration.
from phy.calibration import (
    analyze_calibration_response,
    generate_calibration_sweep,
    run_ber_vs_snr_sweep,
)
# Importa FSKModulator, compute_fft desde phy.fsk.
from phy.fsk import FSKModulator, compute_fft
# Importa export_frames_csv, export_result_png desde viz.plots.
from viz.plots import export_frames_csv, export_result_png

# Fija «BASE_DIR».
BASE_DIR = Path(__file__).resolve().parent.parent
# Fija «STATIC_DIR».
STATIC_DIR = Path(__file__).resolve().parent / "static"
# Fija «LOGS_DIR».
LOGS_DIR = BASE_DIR / "logs"

# Log técnico en archivo aparte (sin exponer trazas crudas al usuario)
logger = logging.getLogger("telecom")
# Comprueba si not logger.handlers.
if not logger.handlers:
    # Ejecuta «setLevel» en esta etapa.
    logger.setLevel(logging.INFO)
    # Comprueba si os.environ.get('VERCEL').
    if os.environ.get("VERCEL"):
        # Fija «fh» con el resultado de «StreamHandler».
        fh = logging.StreamHandler()
    else:
        # Ejecuta «mkdir» en esta etapa.
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        # Fija «fh» con el resultado de «FileHandler».
        fh = logging.FileHandler(LOGS_DIR / "telecom.log", encoding="utf-8")
    # Ejecuta «setFormatter» en esta etapa.
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    # Ejecuta «addHandler» en esta etapa.
    logger.addHandler(fh)


# Define «TransmitRequest», que agrupa este paso para reutilizarlo dentro del módulo.
class TransmitRequest(BaseModel):
    # Fija «text».
    text: str
    # Fija «backend».
    backend: str = "simulado"  # "simulado" | "sounddevice" | "movil"


# Define «RoleSwapRequest», que agrupa este paso para reutilizarlo dentro del módulo.
class RoleSwapRequest(BaseModel):
    # Fija «role».
    role: Optional[str] = None  # Si es None, alterna emisor <-> receptor


# Define «AppState», que agrupa este paso para reutilizarlo dentro del módulo.
class AppState:
    # Define «__init__», que agrupa este paso para reutilizarlo dentro del módulo.
    def __init__(self, simulated_only: bool = True) -> None:
        # Fija la configuración del enlace con el resultado de «TelecomConfig».
        self.cfg = TelecomConfig()
        # Fija «simulated_only».
        self.simulated_only = simulated_only
        # Fija «is_transmitting».
        self.is_transmitting = False
        # Fija «last_message».
        self.last_message: str = "Hola Telecomunicaciones 2026!"
        # Fija «last_result».
        self.last_result: Optional[TransmissionResult] = None
        # Fija «last_ber_sweep».
        self.last_ber_sweep: Optional[Dict[str, Any]] = None
        # Fija «bridge» con el resultado de «BrowserBridgeManager».
        self.bridge = BrowserBridgeManager()
        # Fija «sd_backend» con el resultado de «SoundDeviceBackend».
        self.sd_backend = SoundDeviceBackend()
        # Fija «sim_backend» con el resultado de «SimulatedAudioBackend».
        self.sim_backend = SimulatedAudioBackend(sample_rate=self.cfg.sample_rate)


# Conecta las rutas de FastAPI con el estado del laboratorio y los archivos web.
def create_app(simulated_only: bool = True) -> FastAPI:
    # Fija «app» con el resultado de «FastAPI».
    app = FastAPI(title="Telecomunicaciones — Enlace Ultrasónico FSK/ARQ")
    # Fija el estado compartido por las rutas con el resultado de «AppState».
    state = AppState(simulated_only=simulated_only)
    # Fija «telecom».
    app.state.telecom = state

    # Comprueba si STATIC_DIR.exists().
    if STATIC_DIR.exists():
        # Ejecuta «mount» en esta etapa.
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/lab", response_class=HTMLResponse)
    # Sirve AstraLabs, la demostración didáctica del enlace.
    async def index() -> HTMLResponse:
        # Fija «html_file».
        html_file = STATIC_DIR / "lab.html"
        # Devuelve «HTMLResponse» a quien invocó esta función.
        return HTMLResponse(html_file.read_text(encoding="utf-8"))

    @app.get("/", response_class=HTMLResponse)
    @app.get("/mobile", response_class=HTMLResponse)
    # Sirve el chat que procesa el audio dentro del navegador.
    async def mobile_view() -> HTMLResponse:
        # Fija «html_file».
        html_file = STATIC_DIR / "mobile.html"
        # Devuelve «HTMLResponse» a quien invocó esta función.
        return HTMLResponse(html_file.read_text(encoding="utf-8"))

    @app.get("/sw.js")
    # Sirve el script de caché con el tipo de contenido JavaScript.
    async def service_worker() -> Response:
        # Devuelve «Response» a quien invocó esta función.
        return Response((STATIC_DIR / "sw.js").read_text(encoding="utf-8"), media_type="application/javascript")

    @app.get("/api/status")
    # Informa al laboratorio de la configuración y el estado de la sesión.
    async def get_status() -> Dict[str, Any]:
        # Devuelve el valor calculado a quien invocó esta función.
        return {
            "config": state.cfg.to_dict(),
            "is_transmitting": state.is_transmitting,
            "simulated_only": state.simulated_only,
            "sounddevice_available": state.sd_backend.is_available(),
            "mobile_clients": state.bridge.list_clients(),
            "last_message": state.last_message,
        }

    @app.post("/api/config")
    # Aplica los parámetros del laboratorio después de validar sus límites.
    async def update_config(payload: Dict[str, Any]) -> Dict[str, Any]:
        # Comprueba si state.is_transmitting.
        if state.is_transmitting:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise HTTPException(
                # Pasa el parámetro «status_code» a esta operación.
                status_code=409,
                # Pasa el parámetro «detail» a esta operación.
                detail="Hay una transmisión en curso. Detén o espera a que finalice antes de cambiar parámetros.",
            )
        # Ejecuta el paso con manejo de errores o limpieza al terminar.
        try:
            # Fija «new_cfg» con el resultado de «TelecomConfig».
            new_cfg = TelecomConfig(**{
                **state.cfg.to_dict(),
                **{k: v for k, v in payload.items() if k != "perturbations"},
            })
            # Fija «p_override».
            p_override = payload.get("perturbations") if isinstance(payload.get("perturbations"), dict) else {}
            # Fija «p_dict».
            p_dict = {**state.cfg.to_dict()["perturbations"], **p_override}
            # Fija «perturbations» con el resultado de «PerturbationConfig».
            new_cfg.perturbations = PerturbationConfig(**p_dict)
            # Comprueba si payload.get('audible_mode') is not None and payload.get('audible_mode') != state.cfg.audible_mode.
            if payload.get("audible_mode") is not None and payload.get("audible_mode") != state.cfg.audible_mode:
                # Comprueba si 'freq_0' not in payload and 'freq_1' not in payload.
                if "freq_0" not in payload and "freq_1" not in payload:
                    # Ejecuta «apply_band_preset» en esta etapa.
                    new_cfg.apply_band_preset(bool(payload["audible_mode"]))
            # Comprueba la compatibilidad de los parámetros antes de usarlos.
            new_cfg.validate()
            # Fija la configuración del enlace.
            state.cfg = new_cfg
            # Devuelve el valor calculado a quien invocó esta función.
            return {"ok": True, "config": state.cfg.to_dict()}
        # Recupera el control si se produce «ConfigValidationError».
        except ConfigValidationError as exc:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        # Recupera el control si se produce «Exception».
        except Exception as exc:
            # Ejecuta «exception» en esta etapa.
            logger.exception("Error inesperado actualizando configuración")
            # Detiene este flujo y comunica la causa del error al llamador.
            raise HTTPException(
                # Pasa el parámetro «status_code» a esta operación.
                status_code=400,
                # Pasa el parámetro «detail» a esta operación.
                detail=f"Parámetros inválidos: {exc}",
            ) from exc

    @app.post("/api/role/swap")
    async def swap_role(req: RoleSwapRequest) -> Dict[str, Any]:
        """
        Intercambia el rol entre Emisor y Receptor dentro de la misma app
        para demostrar comunicación Half-Duplex (HDX).
        """
        # Comprueba si req.role in ('emisor', 'receptor').
        if req.role in ("emisor", "receptor"):
            # Fija «role».
            state.cfg.role = req.role  # type: ignore[assignment]
        else:
            # Fija «role».
            state.cfg.role = "receptor" if state.cfg.role == "emisor" else "emisor"

        # Fija «swapped_clients».
        swapped_clients = await state.bridge.swap_roles_half_duplex()
        # Notificar a móviles conectados
        for cid, client in list(state.bridge.clients.items()):
            # Comprueba si client.websocket is not None.
            if client.websocket is not None:
                # Ejecuta el paso con manejo de errores o limpieza al terminar.
                try:
                    # Envía la respuesta con los datos estructurados de esta operación.
                    await client.websocket.send_json(
                        {"type": "role_changed", "role": client.role}
                    )
                # Recupera el control si se produce «Exception».
                except Exception:
                    pass
        # Devuelve el valor calculado a quien invocó esta función.
        return {
            "ok": True,
            "role": state.cfg.role,
            "mobile_clients": swapped_clients,
        }

    @app.post("/api/scenario/{name}")
    async def apply_scenario(name: str) -> Dict[str, Any]:
        """Aplica uno de los escenarios de prueba predefinidos."""
        # Fija «p» con el resultado de «PerturbationConfig».
        p = PerturbationConfig(enabled=False)
        # Comprueba si name == 'ideal'.
        if name == "ideal":
            # Fija «p» con el resultado de «PerturbationConfig».
            p = PerturbationConfig(enabled=False)
        # Comprueba si name == 'ruidoso'.
        elif name == "ruidoso":
            # Fija «p» con el resultado de «PerturbationConfig».
            p = PerturbationConfig(enabled=True, gaussian_noise=True, snr_db=12.0, attenuation_db=3.0)
        # Comprueba si name == 'muy_malo'.
        elif name == "muy_malo":
            # Fija «p» con el resultado de «PerturbationConfig».
            p = PerturbationConfig(
                # Pasa el parámetro «enabled» a esta operación.
                enabled=True,
                # Pasa el parámetro «gaussian_noise» a esta operación.
                gaussian_noise=True,
                # Pasa la relación señal a ruido a esta operación.
                snr_db=4.0,
                # Pasa el parámetro «impulsive_noise_prob» a esta operación.
                impulsive_noise_prob=0.005,
                # Pasa el parámetro «attenuation_db» a esta operación.
                attenuation_db=8.0,
                # Pasa el parámetro «echo_enabled» a esta operación.
                echo_enabled=True,
                # Pasa el parámetro «frame_loss_prob» a esta operación.
                frame_loss_prob=0.25,
            )
        # Comprueba si name == 'romper_crc'.
        elif name == "romper_crc":
            # Fija «p» con el resultado de «PerturbationConfig».
            p = PerturbationConfig(enabled=True, corrupt_next_crc=True)
        # Comprueba si name == 'perder_ack'.
        elif name == "perder_ack":
            # Fija «p» con el resultado de «PerturbationConfig».
            p = PerturbationConfig(enabled=True, drop_next_ack=True)
        # Comprueba si name == 'trama_duplicada'.
        elif name == "trama_duplicada":
            # Fija «p» con el resultado de «PerturbationConfig».
            p = PerturbationConfig(enabled=True, duplicate_next_frame=True)
        # Comprueba si name == 'fuera_de_orden'.
        elif name == "fuera_de_orden":
            # Fija «p» con el resultado de «PerturbationConfig».
            p = PerturbationConfig(enabled=True, reorder_next_frames=True)
        # Comprueba si name == 'cortar_mitad'.
        elif name == "cortar_mitad":
            # Fija «p» con el resultado de «PerturbationConfig».
            p = PerturbationConfig(enabled=True, abort_mid_transmission=True)
        else:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise HTTPException(status_code=404, detail=f"Escenario desconocido: {name}")

        # Fija «perturbations».
        state.cfg.perturbations = p
        # Devuelve el valor calculado a quien invocó esta función.
        return {"ok": True, "scenario": name, "config": state.cfg.to_dict()}

    @app.post("/api/transmit")
    # Ejecuta la simulación del protocolo Python y prepara resultados para el panel anterior.
    async def transmit(req: TransmitRequest) -> Dict[str, Any]:
        # Comprueba si state.is_transmitting.
        if state.is_transmitting:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise HTTPException(status_code=409, detail="Ya existe una transmisión en curso.")
        # Fija «is_transmitting».
        state.is_transmitting = True
        # Ejecuta el paso con manejo de errores o limpieza al terminar.
        try:
            # Comprueba la compatibilidad de los parámetros antes de usarlos.
            state.cfg.validate()
            # Fija «last_message».
            state.last_message = req.text or state.last_message
            # Fija «session» con el resultado de «ARQSession».
            session = ARQSession(state.cfg)
            # Fija el informe de la simulación con el resultado de «run_simulated».
            res = session.run_simulated(req.text)
            # Fija «last_result».
            state.last_result = res

            # Si hay móviles conectados en modo puente, enviamos el audio FSK de ejemplo para reproducir
            if req.backend == "movil" and state.bridge.clients and res.last_tx_waveform:
                # Procesa cada «client» de «list».
                for client in list(state.bridge.clients.values()):
                    # Comprueba si client.role == 'emisor' and client.websocket is not None.
                    if client.role == "emisor" and client.websocket is not None:
                        # Ejecuta el paso con manejo de errores o limpieza al terminar.
                        try:
                            # Envía la respuesta con los datos estructurados de esta operación.
                            await client.websocket.send_json(
                                {
                                    "type": "play_audio",
                                    "sample_rate": state.cfg.sample_rate,
                                    "samples": res.last_tx_waveform,
                                }
                            )
                        # Recupera el control si se produce «Exception».
                        except Exception:
                            pass
                    # Comprueba si client.role == 'receptor' and client.websocket is not None.
                    elif client.role == "receptor" and client.websocket is not None:
                        # Ejecuta el paso con manejo de errores o limpieza al terminar.
                        try:
                            # Envía la respuesta con los datos estructurados de esta operación.
                            await client.websocket.send_json(
                                {
                                    "type": "rx_message",
                                    "text": res.received_text,
                                    "success": res.success,
                                }
                            )
                        # Recupera el control si se produce «Exception».
                        except Exception:
                            pass

            # Fija «rx_arr» con el resultado de «array».
            rx_arr = np.array(res.last_rx_waveform, dtype=np.float32)
            # Fija «freqs, mag_db» con el resultado de «compute_fft».
            freqs, mag_db = compute_fft(rx_arr, state.cfg.sample_rate)
            # Submuestreamos el espectro para respuesta JSON ligera
            step = max(1, len(freqs) // 256)
            # Devuelve el valor calculado a quien invocó esta función.
            return {
                "success": res.success,
                "sent_text": res.sent_text,
                "received_text": res.received_text,
                "sender_state": res.sender_state,
                "receiver_state": res.receiver_state,
                "error_message": res.error_message,
                "frames_log": res.frames_log,
                "arq_timeline": res.arq_timeline,
                "protocol_logs": res.protocol_logs,
                "sent_bits": res.sent_bits[:256],
                "received_bits": res.received_bits[:256],
                "hamming_summary": res.hamming_summary,
                "detection_explanation": res.detection_explanation,
                "tx_waveform": res.last_tx_waveform[:600],
                "rx_waveform": res.last_rx_waveform[:600],
                "fft_freqs": freqs[::step].round(1).tolist(),
                "fft_db": mag_db[::step].round(2).tolist(),
                "metrics": res.metrics,
            }
        # Recupera el control si se produce «ConfigValidationError».
        except ConfigValidationError as exc:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        # Recupera el control si se produce «Exception».
        except Exception as exc:
            # Ejecuta «exception» en esta etapa.
            logger.exception("Fallo durante transmisión")
            # Detiene este flujo y comunica la causa del error al llamador.
            raise HTTPException(
                # Pasa el parámetro «status_code» a esta operación.
                status_code=500,
                # Pasa el parámetro «detail» a esta operación.
                detail=f"Error controlado en transmisión: {exc}",
            ) from exc
        finally:
            # Fija «is_transmitting».
            state.is_transmitting = False

    @app.post("/api/reset")
    # Restablece el estado de la simulación.
    async def reset_session() -> Dict[str, Any]:
        # Fija «is_transmitting».
        state.is_transmitting = False
        # Fija «last_result».
        state.last_result = None
        # Fija la configuración del enlace con el resultado de «TelecomConfig».
        state.cfg = TelecomConfig()
        # Devuelve el valor calculado a quien invocó esta función.
        return {"ok": True, "config": state.cfg.to_dict()}

    @app.post("/api/calibrate")
    # Obtiene una recomendación de banda para el laboratorio de Python.
    async def calibrate_band(backend: str = "simulado") -> Dict[str, Any]:
        # Fija «sweep, freqs, n_tone» con el resultado de «generate_calibration_sweep».
        sweep, freqs, n_tone = generate_calibration_sweep(state.cfg.sample_rate)
        # Comprueba si backend == 'sounddevice' and state.sd_backend.is_available().
        if backend == "sounddevice" and state.sd_backend.is_available():
            # Ejecuta el paso con manejo de errores o limpieza al terminar.
            try:
                # Fija «rec» con el resultado de «play_and_record».
                rec = state.sd_backend.play_and_record(sweep, state.cfg.sample_rate)
            # Recupera el control si se produce «Exception».
            except Exception as exc:
                # Detiene este flujo y comunica la causa del error al llamador.
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        else:
            # Fija «rec» con el resultado de «play_and_record».
            rec = state.sim_backend.play_and_record(sweep, state.cfg.sample_rate)
        # Fija «analysis» con el resultado de «analyze_calibration_response».
        analysis = analyze_calibration_response(rec, freqs, n_tone, state.cfg.sample_rate)
        # Devuelve «analysis» a quien invocó esta función.
        return analysis

    @app.get("/api/ber-sweep")
    # Obtiene el resultado del barrido de niveles de ruido.
    async def get_ber_sweep() -> Dict[str, Any]:
        # Fija los datos del paso actual con el resultado de «run_ber_vs_snr_sweep».
        data = run_ber_vs_snr_sweep()
        # Fija «last_ber_sweep».
        state.last_ber_sweep = data
        # Devuelve los datos del paso actual a quien invocó esta función.
        return data

    @app.get("/api/export/csv")
    # Convierte el registro y las métricas al formato de tabla CSV.
    async def export_csv() -> Response:
        # Comprueba si state.last_result is None.
        if state.last_result is None:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise HTTPException(status_code=404, detail="No hay resultados recientes para exportar.")
        # Fija «csv_text» con el resultado de «export_frames_csv».
        csv_text = export_frames_csv(state.last_result.frames_log, state.last_result.metrics)
        # Devuelve «Response» a quien invocó esta función.
        return Response(
            # Pasa el parámetro «content» a esta operación.
            content=csv_text,
            # Pasa el parámetro «media_type» a esta operación.
            media_type="text/csv",
            # Pasa el parámetro «headers» a esta operación.
            headers={"Content-Disposition": "attachment; filename=telecom_resultados.csv"},
        )

    @app.get("/api/export/png")
    # Genera la imagen con las gráficas de la última simulación.
    async def export_png() -> Response:
        # Comprueba si state.last_result is None.
        if state.last_result is None:
            # Detiene este flujo y comunica la causa del error al llamador.
            raise HTTPException(status_code=404, detail="No hay resultados recientes para exportar.")
        # Fija «png_bytes» con el resultado de «export_result_png».
        png_bytes = export_result_png(
            state.last_result.last_tx_waveform,
            state.last_result.last_rx_waveform,
            state.cfg.sample_rate,
            # Pasa el parámetro «ber_sweep» a esta operación.
            ber_sweep=state.last_ber_sweep,
        )
        # Devuelve «Response» a quien invocó esta función.
        return Response(
            # Pasa el parámetro «content» a esta operación.
            content=png_bytes,
            # Pasa el parámetro «media_type» a esta operación.
            media_type="image/png",
            # Pasa el parámetro «headers» a esta operación.
            headers={"Content-Disposition": "attachment; filename=telecom_osciloscopio.png"},
        )

    @app.websocket("/ws/mobile/{client_id}")
    # Gestiona la conexión de control del puente móvil anterior.
    async def mobile_ws(websocket: WebSocket, client_id: str) -> None:
        # Ejecuta «accept» en esta etapa.
        await websocket.accept()
        # Fija «client».
        client = await state.bridge.register(client_id, websocket)
        # Envía la respuesta con los datos estructurados de esta operación.
        await websocket.send_json({"type": "connected", "client_id": client_id, "role": client.role})
        # Ejecuta el paso con manejo de errores o limpieza al terminar.
        try:
            # Repite el bloque mientras True.
            while True:
                # Fija «msg».
                msg = await websocket.receive_text()
                # Fija los datos del paso actual con el resultado de «loads».
                data = json.loads(msg)
                # Fija «kind» con el resultado de «get».
                kind = data.get("type")
                # Comprueba si kind == 'set_role'.
                if kind == "set_role":
                    # Fija «new_role» con el resultado de «get».
                    new_role = data.get("role", "receptor")
                    # Ejecuta «set_role» en esta etapa.
                    await state.bridge.set_role(client_id, new_role)
                    # Envía la respuesta con los datos estructurados de esta operación.
                    await websocket.send_json({"type": "role_changed", "role": new_role})
                # Comprueba si kind == 'swap_role'.
                elif kind == "swap_role":
                    # Ejecuta «swap_roles_half_duplex» en esta etapa.
                    await state.bridge.swap_roles_half_duplex()
                    # Envía la respuesta con los datos estructurados de esta operación.
                    await websocket.send_json({"type": "role_changed", "role": state.bridge.clients[client_id].role})
                # Comprueba si kind == 'audio_chunk'.
                elif kind == "audio_chunk":
                    # Fija «samples» con el resultado de «array».
                    samples = np.array(data.get("samples", []), dtype=np.float32)
                    # Ejecuta «push_audio_chunk» en esta etapa.
                    state.bridge.push_audio_chunk(client_id, samples)
                # Comprueba si kind == 'send_text'.
                elif kind == "send_text":
                    # Fija «txt» con el resultado de «str».
                    txt = str(data.get("text", ""))
                    # Comprueba si txt.
                    if txt:
                        # Fija «session» con el resultado de «ARQSession».
                        session = ARQSession(state.cfg)
                        # Fija el informe de la simulación con el resultado de «run_simulated».
                        res = session.run_simulated(txt)
                        # Fija «last_result».
                        state.last_result = res
                        # Envía la respuesta con los datos estructurados de esta operación.
                        await websocket.send_json(
                            {
                                "type": "play_audio",
                                "sample_rate": state.cfg.sample_rate,
                                "samples": res.last_tx_waveform,
                                "sent_text": txt,
                            }
                        )
                        # Procesa cada «other_id, other» de «list».
                        for other_id, other in list(state.bridge.clients.items()):
                            # Comprueba si other_id != client_id and other.websocket is not None.
                            if other_id != client_id and other.websocket is not None:
                                # Envía la respuesta con los datos estructurados de esta operación.
                                await other.websocket.send_json(
                                    {
                                        "type": "rx_message",
                                        "text": res.received_text,
                                        "success": res.success,
                                        "metrics": res.metrics,
                                        "frame_bytes": len(txt.encode("utf-8")) + 4,
                                    }
                                )
        # Recupera el control si se produce «WebSocketDisconnect».
        except WebSocketDisconnect:
            # Ejecuta «unregister» en esta etapa.
            await state.bridge.unregister(client_id)
        # Recupera el control si se produce «Exception».
        except Exception as exc:
            # Ejecuta «warning» en esta etapa.
            logger.warning("WebSocket móvil cerrado con error: %s", exc)
            # Ejecuta «unregister» en esta etapa.
            await state.bridge.unregister(client_id)

    # Devuelve «app» a quien invocó esta función.
    return app
