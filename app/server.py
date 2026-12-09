"""
app/server.py — Servidor FastAPI, API de Control y Puente WebSocket Móvil.

Expone el panel de control osciloscopio, la vista móvil (con intercambio de rol
Emisor/Receptor para Half-Duplex), los escenarios de prueba, la calibración de
banda, el barrido BER vs SNR y la exportación CSV/PNG.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from audio.browser_bridge import BrowserBridgeManager
from audio.simulated import SimulatedAudioBackend
from audio.sounddevice_backend import SoundDeviceBackend
from config import ConfigValidationError, PerturbationConfig, TelecomConfig
from link.arq import ARQSession, TransmissionResult
from phy.calibration import (
    analyze_calibration_response,
    generate_calibration_sweep,
    run_ber_vs_snr_sweep,
)
from phy.fsk import FSKModulator, compute_fft
from viz.plots import export_frames_csv, export_result_png

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
LOGS_DIR = BASE_DIR / "logs"

# Log técnico en archivo aparte (sin exponer trazas crudas al usuario)
logger = logging.getLogger("telecom")
if not logger.handlers:
    logger.setLevel(logging.INFO)
    if os.environ.get("VERCEL"):
        fh = logging.StreamHandler()
    else:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(LOGS_DIR / "telecom.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(fh)


class TransmitRequest(BaseModel):
    text: str
    backend: str = "simulado"  # "simulado" | "sounddevice" | "movil"


class RoleSwapRequest(BaseModel):
    role: Optional[str] = None  # Si es None, alterna emisor <-> receptor


class AppState:
    def __init__(self, simulated_only: bool = True) -> None:
        self.cfg = TelecomConfig()
        self.simulated_only = simulated_only
        self.is_transmitting = False
        self.last_message: str = "Hola Telecomunicaciones 2026!"
        self.last_result: Optional[TransmissionResult] = None
        self.last_ber_sweep: Optional[Dict[str, Any]] = None
        self.bridge = BrowserBridgeManager()
        self.sd_backend = SoundDeviceBackend()
        self.sim_backend = SimulatedAudioBackend(sample_rate=self.cfg.sample_rate)


def create_app(simulated_only: bool = True) -> FastAPI:
    app = FastAPI(title="Telecomunicaciones — Enlace Ultrasónico FSK/ARQ")
    state = AppState(simulated_only=simulated_only)
    app.state.telecom = state

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/lab", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        html_file = STATIC_DIR / "lab.html"
        return HTMLResponse(html_file.read_text(encoding="utf-8"))

    @app.get("/", response_class=HTMLResponse)
    @app.get("/mobile", response_class=HTMLResponse)
    async def mobile_view() -> HTMLResponse:
        html_file = STATIC_DIR / "mobile.html"
        return HTMLResponse(html_file.read_text(encoding="utf-8"))

    @app.get("/sw.js")
    async def service_worker() -> Response:
        return Response((STATIC_DIR / "sw.js").read_text(encoding="utf-8"), media_type="application/javascript")

    @app.get("/api/status")
    async def get_status() -> Dict[str, Any]:
        return {
            "config": state.cfg.to_dict(),
            "is_transmitting": state.is_transmitting,
            "simulated_only": state.simulated_only,
            "sounddevice_available": state.sd_backend.is_available(),
            "mobile_clients": state.bridge.list_clients(),
            "last_message": state.last_message,
        }

    @app.post("/api/config")
    async def update_config(payload: Dict[str, Any]) -> Dict[str, Any]:
        if state.is_transmitting:
            raise HTTPException(
                status_code=409,
                detail="Hay una transmisión en curso. Detén o espera a que finalice antes de cambiar parámetros.",
            )
        try:
            new_cfg = TelecomConfig(**{
                **state.cfg.to_dict(),
                **{k: v for k, v in payload.items() if k != "perturbations"},
            })
            p_override = payload.get("perturbations") if isinstance(payload.get("perturbations"), dict) else {}
            p_dict = {**state.cfg.to_dict()["perturbations"], **p_override}
            new_cfg.perturbations = PerturbationConfig(**p_dict)
            if payload.get("audible_mode") is not None and payload.get("audible_mode") != state.cfg.audible_mode:
                if "freq_0" not in payload and "freq_1" not in payload:
                    new_cfg.apply_band_preset(bool(payload["audible_mode"]))
            new_cfg.validate()
            state.cfg = new_cfg
            return {"ok": True, "config": state.cfg.to_dict()}
        except ConfigValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Error inesperado actualizando configuración")
            raise HTTPException(
                status_code=400,
                detail=f"Parámetros inválidos: {exc}",
            ) from exc

    @app.post("/api/role/swap")
    async def swap_role(req: RoleSwapRequest) -> Dict[str, Any]:
        """
        Intercambia el rol entre Emisor y Receptor dentro de la misma app
        para demostrar comunicación Half-Duplex (HDX).
        """
        if req.role in ("emisor", "receptor"):
            state.cfg.role = req.role  # type: ignore[assignment]
        else:
            state.cfg.role = "receptor" if state.cfg.role == "emisor" else "emisor"

        swapped_clients = await state.bridge.swap_roles_half_duplex()
        # Notificar a móviles conectados
        for cid, client in list(state.bridge.clients.items()):
            if client.websocket is not None:
                try:
                    await client.websocket.send_json(
                        {"type": "role_changed", "role": client.role}
                    )
                except Exception:
                    pass
        return {
            "ok": True,
            "role": state.cfg.role,
            "mobile_clients": swapped_clients,
        }

    @app.post("/api/scenario/{name}")
    async def apply_scenario(name: str) -> Dict[str, Any]:
        """Aplica uno de los escenarios de prueba predefinidos."""
        p = PerturbationConfig(enabled=False)
        if name == "ideal":
            p = PerturbationConfig(enabled=False)
        elif name == "ruidoso":
            p = PerturbationConfig(enabled=True, gaussian_noise=True, snr_db=12.0, attenuation_db=3.0)
        elif name == "muy_malo":
            p = PerturbationConfig(
                enabled=True,
                gaussian_noise=True,
                snr_db=4.0,
                impulsive_noise_prob=0.005,
                attenuation_db=8.0,
                echo_enabled=True,
                frame_loss_prob=0.25,
            )
        elif name == "romper_crc":
            p = PerturbationConfig(enabled=True, corrupt_next_crc=True)
        elif name == "perder_ack":
            p = PerturbationConfig(enabled=True, drop_next_ack=True)
        elif name == "trama_duplicada":
            p = PerturbationConfig(enabled=True, duplicate_next_frame=True)
        elif name == "fuera_de_orden":
            p = PerturbationConfig(enabled=True, reorder_next_frames=True)
        elif name == "cortar_mitad":
            p = PerturbationConfig(enabled=True, abort_mid_transmission=True)
        else:
            raise HTTPException(status_code=404, detail=f"Escenario desconocido: {name}")

        state.cfg.perturbations = p
        return {"ok": True, "scenario": name, "config": state.cfg.to_dict()}

    @app.post("/api/transmit")
    async def transmit(req: TransmitRequest) -> Dict[str, Any]:
        if state.is_transmitting:
            raise HTTPException(status_code=409, detail="Ya existe una transmisión en curso.")
        state.is_transmitting = True
        try:
            state.cfg.validate()
            state.last_message = req.text or state.last_message
            session = ARQSession(state.cfg)
            res = session.run_simulated(req.text)
            state.last_result = res

            # Si hay móviles conectados en modo puente, enviamos el audio FSK de ejemplo para reproducir
            if req.backend == "movil" and state.bridge.clients and res.last_tx_waveform:
                for client in list(state.bridge.clients.values()):
                    if client.role == "emisor" and client.websocket is not None:
                        try:
                            await client.websocket.send_json(
                                {
                                    "type": "play_audio",
                                    "sample_rate": state.cfg.sample_rate,
                                    "samples": res.last_tx_waveform,
                                }
                            )
                        except Exception:
                            pass
                    elif client.role == "receptor" and client.websocket is not None:
                        try:
                            await client.websocket.send_json(
                                {
                                    "type": "rx_message",
                                    "text": res.received_text,
                                    "success": res.success,
                                }
                            )
                        except Exception:
                            pass

            rx_arr = np.array(res.last_rx_waveform, dtype=np.float32)
            freqs, mag_db = compute_fft(rx_arr, state.cfg.sample_rate)
            # Submuestreamos el espectro para respuesta JSON ligera
            step = max(1, len(freqs) // 256)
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
        except ConfigValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Fallo durante transmisión")
            raise HTTPException(
                status_code=500,
                detail=f"Error controlado en transmisión: {exc}",
            ) from exc
        finally:
            state.is_transmitting = False

    @app.post("/api/reset")
    async def reset_session() -> Dict[str, Any]:
        state.is_transmitting = False
        state.last_result = None
        state.cfg = TelecomConfig()
        return {"ok": True, "config": state.cfg.to_dict()}

    @app.post("/api/calibrate")
    async def calibrate_band(backend: str = "simulado") -> Dict[str, Any]:
        sweep, freqs, n_tone = generate_calibration_sweep(state.cfg.sample_rate)
        if backend == "sounddevice" and state.sd_backend.is_available():
            try:
                rec = state.sd_backend.play_and_record(sweep, state.cfg.sample_rate)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        else:
            rec = state.sim_backend.play_and_record(sweep, state.cfg.sample_rate)
        analysis = analyze_calibration_response(rec, freqs, n_tone, state.cfg.sample_rate)
        return analysis

    @app.get("/api/ber-sweep")
    async def get_ber_sweep() -> Dict[str, Any]:
        data = run_ber_vs_snr_sweep()
        state.last_ber_sweep = data
        return data

    @app.get("/api/export/csv")
    async def export_csv() -> Response:
        if state.last_result is None:
            raise HTTPException(status_code=404, detail="No hay resultados recientes para exportar.")
        csv_text = export_frames_csv(state.last_result.frames_log, state.last_result.metrics)
        return Response(
            content=csv_text,
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=telecom_resultados.csv"},
        )

    @app.get("/api/export/png")
    async def export_png() -> Response:
        if state.last_result is None:
            raise HTTPException(status_code=404, detail="No hay resultados recientes para exportar.")
        png_bytes = export_result_png(
            state.last_result.last_tx_waveform,
            state.last_result.last_rx_waveform,
            state.cfg.sample_rate,
            ber_sweep=state.last_ber_sweep,
        )
        return Response(
            content=png_bytes,
            media_type="image/png",
            headers={"Content-Disposition": "attachment; filename=telecom_osciloscopio.png"},
        )

    @app.websocket("/ws/mobile/{client_id}")
    async def mobile_ws(websocket: WebSocket, client_id: str) -> None:
        await websocket.accept()
        client = await state.bridge.register(client_id, websocket)
        await websocket.send_json({"type": "connected", "client_id": client_id, "role": client.role})
        try:
            while True:
                msg = await websocket.receive_text()
                data = json.loads(msg)
                kind = data.get("type")
                if kind == "set_role":
                    new_role = data.get("role", "receptor")
                    await state.bridge.set_role(client_id, new_role)
                    await websocket.send_json({"type": "role_changed", "role": new_role})
                elif kind == "swap_role":
                    await state.bridge.swap_roles_half_duplex()
                    await websocket.send_json({"type": "role_changed", "role": state.bridge.clients[client_id].role})
                elif kind == "audio_chunk":
                    samples = np.array(data.get("samples", []), dtype=np.float32)
                    state.bridge.push_audio_chunk(client_id, samples)
                elif kind == "send_text":
                    txt = str(data.get("text", ""))
                    if txt:
                        session = ARQSession(state.cfg)
                        res = session.run_simulated(txt)
                        state.last_result = res
                        await websocket.send_json(
                            {
                                "type": "play_audio",
                                "sample_rate": state.cfg.sample_rate,
                                "samples": res.last_tx_waveform,
                                "sent_text": txt,
                            }
                        )
                        for other_id, other in list(state.bridge.clients.items()):
                            if other_id != client_id and other.websocket is not None:
                                await other.websocket.send_json(
                                    {
                                        "type": "rx_message",
                                        "text": res.received_text,
                                        "success": res.success,
                                        "metrics": res.metrics,
                                        "frame_bytes": len(txt.encode("utf-8")) + 4,
                                    }
                                )
        except WebSocketDisconnect:
            await state.bridge.unregister(client_id)
        except Exception as exc:
            logger.warning("WebSocket móvil cerrado con error: %s", exc)
            await state.bridge.unregister(client_id)

    return app
