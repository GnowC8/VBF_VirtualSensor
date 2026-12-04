"""FastAPI local workbench server; receives PipelineFactory from main.py."""

import ast
import asyncio
import base64
import hashlib
import json
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from bowlfeeder.application.runtime import ConfigurationError, parse_config_document
from bowlfeeder.ui.offline import register_offline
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


def development_files(root: Path) -> dict[str, str] | None:
    """Small explicit watch set; never scan datasets, outputs, SDK or environments."""
    found = {}
    for directory in (STATIC_DIR, root / "configs"):
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if (
                not path.is_file()
                or path.is_symlink()
                or any(part.startswith(".") or part == "__pycache__" for part in path.parts)
            ):
                continue
            try:
                key = (
                    "static/" + path.relative_to(STATIC_DIR).as_posix()
                    if path.is_relative_to(STATIC_DIR)
                    else "configs/" + path.relative_to(root / "configs").as_posix()
                )
                content = path.read_bytes()
                if path.suffix in (".json", ".yaml", ".yml"):
                    if path.suffix == ".json":
                        json.loads(content)
                    else:
                        parse_config_document(content.decode("utf-8"))
                found[key] = hashlib.sha256(content).hexdigest()
            except (OSError, ValueError, UnicodeError, ConfigurationError):
                return None  # Wait for a complete valid write; do not emit false deletion.
    return found


class DevelopmentChanges:
    """Emit only after two consecutive stable polls (quiet period >= 500 ms)."""

    def __init__(self, initial):
        self.accepted = initial or {}
        self.candidate = initial or {}

    def poll(self, current):
        if current is None:
            self.candidate = self.accepted
            return []
        if current != self.candidate:
            self.candidate = current
            return []
        changes = sorted(
            k
            for k in current.keys() | self.accepted.keys()
            if current.get(k) != self.accepted.get(k)
        )
        self.accepted = current
        return changes


def create_app(
    *,
    pipeline_factory: PipelineFactory,
    camera_discovery=None,
    workbench_factory=None,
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

    @asynccontextmanager
    async def lifespan(app):
        yield
        if workbench is not None:
            if learning := getattr(workbench, "seed_learning", None):
                await asyncio.to_thread(learning.shutdown)
            await asyncio.to_thread(workbench.shutdown)
        await asyncio.to_thread(manager.shutdown)

    app = FastAPI(title="Bowl Feeder Virtual Sensor UI", version="0.1.0", lifespan=lifespan)
    app.state.run_manager = manager
    app.state.stopping = False
    register_offline(
        app,
        pipeline_factory,
        resolved_root.parent,
        draft_root=resolved_root / "data/working/temp_draft/images",
    )
    workbench = workbench_factory() if workbench_factory else None
    if workbench_factory:
        from bowlfeeder.ui.workbench import register_workbench

        register_workbench(app, workbench, resolved_root)

    @app.get("/legacy")
    def legacy():
        return FileResponse(STATIC_DIR / "index.html")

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
        return FileResponse(STATIC_DIR / ("workbench.html" if workbench_factory else "index.html"))

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "dev_reload": dev_reload}

    @app.get("/api/cameras")
    def cameras():
        if camera_discovery is None:
            raise HTTPException(status_code=503, detail="Camera discovery unavailable")
        try:
            return camera_discovery()
        except Exception as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/configs/default")
    def default_config() -> dict[str, str]:
        candidate = resolved_root / "configs" / "synthetic.yaml"
        text = (
            candidate.read_text(encoding="utf-8")
            if candidate.is_file()
            else _DEFAULT_SYNTHETIC_YAML
        )
        return {"yaml": text}

    @app.get("/api/development/data")
    def development_data(path: str):
        if not dev_reload:
            raise HTTPException(status_code=404)
        base = resolved_root / "configs" if path.startswith("configs/") else STATIC_DIR
        relative = path.split("/", 1)[-1]
        target = (base / relative).resolve()
        if not target.is_relative_to(base.resolve()) or target.suffix not in (
            ".json",
            ".yaml",
            ".yml",
        ):
            raise HTTPException(status_code=400, detail="Not a development data file")
        try:
            content = target.read_text(encoding="utf-8")
            data = (
                json.loads(content) if target.suffix == ".json" else parse_config_document(content)
            )
            return {"path": path, "text": content, "data": data}
        except (OSError, ValueError, ConfigurationError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/session")
    def current_session():
        session = manager.latest()
        return {"boot_id": boot_id, "run": session.status_payload() if session else None}

    @app.post("/api/development/shutdown")
    async def development_shutdown(request: Request):
        token = os.environ.get("BOWLFEEDER_DEV_TOKEN")
        if not dev_reload or not token or request.headers.get("x-development-token") != token:
            raise HTTPException(status_code=404)
        app.state.stopping = True
        if workbench is not None:
            await asyncio.to_thread(workbench.shutdown)
        await asyncio.to_thread(manager.shutdown)
        app.state.development_shutdown()
        return {"stopping": True}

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
        if cfg.source.kind == "mindvision":
            if camera_discovery is None:
                raise HTTPException(status_code=503, detail="Camera discovery unavailable")
            try:
                available = camera_discovery()
                device = next(
                    (d for d in available["devices"] if d["index"] == cfg.source.camera_index), None
                )
                if device is None or not device["reachable"]:
                    raise ValueError("Camera chưa liên lạc được; kiểm tra kết nối/ping")
            except Exception as exc:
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
            while not app.state.stopping:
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
            changes = DevelopmentChanges(await asyncio.to_thread(development_files, resolved_root))
            await websocket.send_json({"type": "hello", "boot_id": boot_id})
            try:
                while not app.state.stopping:
                    await asyncio.sleep(0.5)
                    files = changes.poll(await asyncio.to_thread(development_files, resolved_root))
                    if files:
                        await websocket.send_json({"type": "change", "files": files})
                    else:
                        await websocket.send_json({"type": "heartbeat"})
            except WebSocketDisconnect:
                return

    return app


def run_server(
    *,
    pipeline_factory: PipelineFactory,
    camera_discovery=None,
    workbench_factory=None,
    host: str = "127.0.0.1",
    port: int = 8000,
    output_root: Path | None = None,
    repo_root: Path | None = None,
    reload: bool = False,
    reload_app_factory: str | None = None,
    reload_dirs: list[str] | None = None,
) -> None:
    if reload:
        development_supervisor(host, port, output_root, repo_root, reload_dirs)
        return
    app = create_app(
        pipeline_factory=pipeline_factory,
        camera_discovery=camera_discovery,
        workbench_factory=workbench_factory,
        output_root=output_root,
        repo_root=repo_root,
        dev_reload=os.environ.get("BOWLFEEDER_DEV_WORKER") == "1",
    )
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="info"))
    app.state.development_shutdown = lambda: setattr(server, "should_exit", True)
    server.run()


def python_sources(directories):
    found = {}
    try:
        for directory in directories:
            for path in Path(directory).rglob("*.py"):
                if path.is_symlink() or "__pycache__" in path.parts:
                    continue
                content = path.read_bytes()
                ast.parse(content, filename=str(path))
                found[str(path)] = hashlib.sha256(content).hexdigest()
    except (OSError, SyntaxError):
        return None
    return found


def development_gateway(root, backend_url, status):
    """Long-lived static shell; only API and acquisition sockets use the reload worker."""
    import httpx
    from fastapi.responses import JSONResponse, StreamingResponse

    app = FastAPI()

    @app.middleware("http")
    async def no_cache(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    @app.get("/workbench")
    def shell():
        return FileResponse(STATIC_DIR / "workbench.html")

    @app.get("/legacy")
    def legacy():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "dev_reload": True, "backend": dict(status)}

    @app.get("/api/workbench/config")
    def configuration():
        return json.loads((root / "configs/workbench.json").read_text(encoding="utf-8"))

    @app.websocket("/ws/dev-reload")
    async def changes(ws: WebSocket):
        await ws.accept()
        tracker = DevelopmentChanges(await asyncio.to_thread(development_files, root))
        await ws.send_json({"type": "hello", "boot_id": "persistent-shell"})
        try:
            while True:
                await ws.send_json({"type": "backend", **status})
                changed = tracker.poll(await asyncio.to_thread(development_files, root))
                if changed:
                    await ws.send_json({"type": "change", "files": changed})
                await asyncio.sleep(0.5)
        except (WebSocketDisconnect, OSError, RuntimeError):
            return

    @app.websocket("/{path:path}")
    async def socket_proxy(ws: WebSocket, path: str):
        from websockets.asyncio.client import connect

        await ws.accept()
        try:
            async with connect(
                backend_url.replace("http://", "ws://") + "/" + path, max_size=None, proxy=None
            ) as upstream:

                async def to_backend():
                    while True:
                        event = await ws.receive()
                        if event["type"] == "websocket.disconnect":
                            return
                        await upstream.send(event.get("text") or event.get("bytes"))

                async def to_browser():
                    async for data in upstream:
                        if isinstance(data, str):
                            await ws.send_text(data)
                        else:
                            await ws.send_bytes(data)

                tasks = [asyncio.create_task(to_backend()), asyncio.create_task(to_browser())]
                try:
                    await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
        except Exception:
            pass
        finally:
            try:
                await ws.close(code=1012)
            except RuntimeError:
                pass

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD"])
    async def proxy(request: Request, path: str):
        if not status["ready"]:
            return JSONResponse({"detail": status["message"]}, status_code=503)
        client = httpx.AsyncClient(timeout=None)
        headers = {
            k: v
            for k, v in request.headers.items()
            if k.lower() not in ("host", "connection", "transfer-encoding")
        }
        try:
            upstream = await client.send(
                client.build_request(
                    request.method,
                    backend_url + "/" + path,
                    params=request.query_params,
                    headers=headers,
                    content=request.stream(),
                ),
                stream=True,
            )
        except httpx.HTTPError:
            await client.aclose()
            return JSONResponse({"detail": "Backend restarting; please wait"}, status_code=503)

        async def body():
            try:
                async for chunk in upstream.aiter_raw():
                    yield chunk
            finally:
                await upstream.aclose()
                await client.aclose()

        response_headers = {
            k: v
            for k, v in upstream.headers.items()
            if k.lower() not in ("connection", "transfer-encoding")
        }
        return StreamingResponse(body(), status_code=upstream.status_code, headers=response_headers)

    return app


def development_supervisor(host, port, output_root, repo_root, directories):
    import socket

    import httpx

    root = Path(repo_root or Path.cwd())
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        worker_port = reservation.getsockname()[1]
    backend_url = f"http://127.0.0.1:{worker_port}"
    token = uuid4().hex
    env = dict(
        os.environ,
        PYTHONDONTWRITEBYTECODE="1",
        BOWLFEEDER_DEV_WORKER="1",
        BOWLFEEDER_DEV_TOKEN=token,
    )
    command = [
        sys.executable,
        "-B",
        "-m",
        "bowlfeeder",
        "ui",
        "--host",
        "127.0.0.1",
        "--port",
        str(worker_port),
    ]
    if output_root is not None:
        command.extend(["--output-dir", str(output_root)])
    status = {"ready": False, "message": "Backend starting…", "generation": 0}
    app = development_gateway(root, backend_url, status)
    directories = directories or [str(Path(__file__).resolve().parents[1])]

    @asynccontextmanager
    async def lifespan(app):
        worker = None
        wanted_camera = None
        tracker = DevelopmentChanges(python_sources(directories))

        async with httpx.AsyncClient(base_url=backend_url, timeout=5) as client:

            async def stop():
                if worker is None or worker.poll() is not None:
                    return
                response = await client.post(
                    "/api/development/shutdown", headers={"x-development-token": token}, timeout=30
                )
                response.raise_for_status()
                await asyncio.to_thread(worker.wait, 30)

            async def monitor():
                nonlocal worker, wanted_camera
                while True:
                    try:
                        if worker is None or worker.poll() is not None:
                            status.update(ready=False, message="Backend starting…")
                            worker = subprocess.Popen(command, cwd=root, env=env)
                            while worker.poll() is None:
                                try:
                                    health = await client.get("/api/health")
                                    if health.status_code == 200:
                                        break
                                except httpx.HTTPError:
                                    pass
                                await asyncio.sleep(0.3)
                            if worker.poll() is not None:
                                status["message"] = "Backend startup failed; retrying…"
                                await asyncio.sleep(2)
                                continue
                            message = "Backend ready"
                            if wanted_camera:
                                try:
                                    devices = (await client.get("/api/workbench/devices")).json()[
                                        "devices"
                                    ]
                                    found = next(
                                        d for d in devices if d.get("serial") == wanted_camera
                                    )
                                    response = await client.post(
                                        "/api/workbench/action",
                                        json={"action": "connect", "index": found["index"]},
                                    )
                                    response.raise_for_status()
                                    await client.post(
                                        "/api/workbench/action",
                                        json={"action": "mode", "mode": "online"},
                                    )
                                    message = "Camera restored · Connected · Idle"
                                except Exception as exc:
                                    message = f"Camera reconnect failed: {exc}"
                            status.update(
                                ready=True, message=message, generation=status["generation"] + 1
                            )
                        changed = tracker.poll(await asyncio.to_thread(python_sources, directories))
                        if changed:
                            status.update(
                                ready=False, message="Backend restarting · acquisition stopped"
                            )
                            await stop()
                        elif status["ready"]:
                            try:
                                response = await client.get("/api/workbench/state")
                                current = response.json()
                                wanted_camera = (current.get("device") or {}).get("serial")
                            except (httpx.HTTPError, ValueError):
                                pass
                    except Exception as exc:
                        status.update(ready=False, message=f"Backend restart error: {exc}")
                    await asyncio.sleep(0.5)

            task = asyncio.create_task(monitor())
            try:
                yield
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                await stop()

    app.router.lifespan_context = lifespan
    uvicorn.run(app, host=host, port=port, log_level="info")
