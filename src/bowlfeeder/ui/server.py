"""FastAPI local workbench server; receives PipelineFactory from main.py."""

import asyncio
import base64
from pathlib import Path
from typing import Any
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from bowlfeeder.application.runtime import ConfigurationError
from bowlfeeder.ui.presenter import encode_frame_jpeg, serialize_step_metadata
from bowlfeeder.ui.session import (
    PipelineFactory,
    RunManager,
    RunSession,
    parse_yaml_config_text,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"

_DEFAULT_SYNTHETIC_YAML = """schema_version: 2
source:
  kind: synthetic
  width: 320
  height: 240
  pixel_format: bgr8
  frames: 60
  fps: 30.0
runtime:
  max_consecutive_timeouts: 3
logging:
  level: INFO
"""


class ConfigPayload(BaseModel):
    yaml: str


def _snapshot_response(session: RunSession, record) -> dict[str, Any]:
    jpeg = encode_frame_jpeg(record.frame)
    meta = serialize_step_metadata(
        frame=record.frame,
        detections=record.detections,
        step=record.step,
        events=record.events,
        correlations=record.correlations,
        counts=record.counts,
        config=session.config,
    )
    return {
        "metadata": meta,
        "image_b64": base64.b64encode(jpeg).decode("ascii"),
    }


def _static_mtime_ns() -> int:
    if not STATIC_DIR.is_dir():
        return 0
    return max((p.stat().st_mtime_ns for p in STATIC_DIR.iterdir() if p.is_file()), default=0)


def create_app(
    *,
    pipeline_factory: PipelineFactory,
    output_root: Path | None = None,
    repo_root: Path | None = None,
    dev_reload: bool = False,
) -> FastAPI:
    resolved_root = repo_root if repo_root is not None else Path.cwd()
    resolved_output = output_root if output_root is not None else resolved_root / "output"
    boot_id = uuid4().hex
    manager = RunManager(
        pipeline_factory=pipeline_factory,
        output_root=resolved_output,
        repo_root=resolved_root,
    )

    app = FastAPI(title="Bowl Feeder Virtual Sensor UI", version="0.1.0")
    app.state.run_manager = manager
    if dev_reload:

        @app.middleware("http")
        async def _no_store_static(request: Request, call_next):
            response = await call_next(request)
            if request.url.path == "/" or request.url.path.startswith("/static/"):
                response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
            return response

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "dev_reload": dev_reload}

    @app.get("/api/configs/default")
    def default_config() -> dict[str, str]:
        candidate = resolved_root / "configs" / "synthetic.yaml"
        text = (
            candidate.read_text(encoding="utf-8")
            if candidate.is_file()
            else _DEFAULT_SYNTHETIC_YAML
        )
        return {"yaml": text}

    @app.post("/api/configs/validate")
    def validate_config(payload: ConfigPayload) -> dict[str, Any]:
        try:
            cfg = parse_yaml_config_text(payload.yaml, resolved_output / ".tmp_cfg")
        except ConfigurationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"valid": True, "source_kind": cfg.source.kind}

    @app.post("/api/runs", status_code=201)
    def start_run(payload: ConfigPayload) -> dict[str, Any]:
        try:
            cfg = parse_yaml_config_text(payload.yaml, resolved_output / ".tmp_cfg")
        except ConfigurationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        try:
            session = manager.start_run(cfg, payload.yaml)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"run_id": session.run_id, "status": session.status, "mode": cfg.source.kind}

    def _get_session(run_id: str) -> RunSession:
        try:
            return manager.get(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/runs/{run_id}")
    def run_status(run_id: str) -> dict[str, Any]:
        return _get_session(run_id).status_payload()

    @app.post("/api/runs/{run_id}/pause")
    def pause_run(run_id: str) -> dict[str, str]:
        return {"status": _get_session(run_id).pause()}

    @app.post("/api/runs/{run_id}/resume")
    def resume_run(run_id: str) -> dict[str, str]:
        return {"status": _get_session(run_id).resume()}

    @app.post("/api/runs/{run_id}/step")
    def step_run(run_id: str) -> dict[str, str]:
        session = _get_session(run_id)
        try:
            session.step_once()
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"status": session.status}

    @app.post("/api/runs/{run_id}/stop")
    def stop_run(run_id: str) -> dict[str, str]:
        session = _get_session(run_id)
        session.stop()
        return {"status": "stopping"}

    @app.post("/api/runs/{run_id}/save")
    def save_run(run_id: str) -> dict[str, str]:
        try:
            run_dir = manager.save_run(run_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"run_dir": str(run_dir)}

    @app.get("/api/runs/{run_id}/frames/latest")
    def latest_frame(run_id: str) -> dict[str, Any]:
        session = _get_session(run_id)
        record = session.get_latest_frame()
        if record is None:
            raise HTTPException(status_code=404, detail="No buffered frames yet")
        return _snapshot_response(session, record)

    @app.get("/api/runs/{run_id}/frames/{sequence}")
    def frame_by_sequence(run_id: str, sequence: int) -> dict[str, Any]:
        session = _get_session(run_id)
        record = session.get_buffered_frame(sequence)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Sequence {sequence} not in buffer")
        return _snapshot_response(session, record)

    @app.websocket("/ws/runs/{run_id}")
    async def run_stream(websocket: WebSocket, run_id: str) -> None:
        try:
            session = manager.get(run_id)
        except KeyError:
            await websocket.close(code=4404)
            return
        await websocket.accept()
        last_seq = -1
        try:
            while True:
                record = await asyncio.to_thread(session.wait_next_preview, last_seq, 0.2)
                if record is not None:
                    last_seq = record.sequence
                    payload = await asyncio.to_thread(_snapshot_response, session, record)
                    await websocket.send_json({"type": "frame", **payload})
                await websocket.send_json({"type": "status", "status": session.status_payload()})
                if session.status in ("completed", "stopped", "failed") and (
                    record is None or last_seq >= session.frames_processed - 1
                ):
                    break
        except WebSocketDisconnect:
            return

    if dev_reload:

        @app.websocket("/ws/dev-reload")
        async def dev_reload_ws(websocket: WebSocket) -> None:
            await websocket.accept()
            last_mtime = _static_mtime_ns()
            await websocket.send_json({"type": "hello", "boot_id": boot_id})
            try:
                while True:
                    await asyncio.sleep(0.5)
                    current_mtime = _static_mtime_ns()
                    if current_mtime != last_mtime:
                        last_mtime = current_mtime
                        await websocket.send_json({"type": "reload"})
            except WebSocketDisconnect:
                return

    return app


def run_server(
    *,
    pipeline_factory: PipelineFactory,
    host: str = "127.0.0.1",
    port: int = 8000,
    output_root: Path | None = None,
    repo_root: Path | None = None,
    reload: bool = False,
    reload_app_factory: str | None = None,
    reload_dirs: list[str] | None = None,
) -> None:
    if reload and reload_app_factory is not None:
        uvicorn.run(
            reload_app_factory,
            host=host,
            port=port,
            reload=True,
            factory=True,
            reload_dirs=reload_dirs,
            log_level="info",
        )
        return
    app = create_app(
        pipeline_factory=pipeline_factory,
        output_root=output_root,
        repo_root=repo_root,
        dev_reload=reload,
    )
    uvicorn.run(app, host=host, port=port, log_level="info")
