"""HTTP adapter for the shared research-workbench shell."""

import asyncio
import base64
import json
import os
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response

from bowlfeeder.ui.offline import extraction_frame_name
from bowlfeeder.ui.presenter import encode_frame_jpeg


def register_workbench(app, service, root):
    static = Path(__file__).parent / "static"

    @app.get("/workbench")
    def shell():
        return FileResponse(static / "workbench.html")

    @app.get("/api/workbench/config")
    def configuration():
        return json.loads((root / "configs/workbench.json").read_text(encoding="utf-8"))

    if service is None:
        return

    def action(call):
        try:
            return call()
        except (ValueError, RuntimeError, OSError) as exc:
            raise HTTPException(status_code=422, detail=f"{type(exc).__name__}: {exc}") from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc

    @app.get("/api/workbench/state")
    def state():
        return service.state()

    @app.get("/api/workbench/devices")
    def devices():
        return action(service.discovery)

    @app.post("/api/workbench/action")
    def command(payload: dict):
        name = payload.get("action")
        operations = {
            "connect": lambda: service.connect(payload.get("index")),
            "disconnect": service.disconnect,
            "close": service.close_video,
            "mode": lambda: service.select_mode(payload.get("mode")),
            "open": lambda: service.open_video(payload.get("path")),
            "start": service.start,
            "stop": service.stop,
            "seek": lambda: service.seek(payload.get("index")),
        }
        if name not in operations:
            raise HTTPException(status_code=400, detail="Unknown action")
        action(operations[name])
        return service.state()

    @app.get("/api/workbench/folders")
    def folders(path: str = "D:/"):
        current = Path(path)
        if not current.is_absolute() or not current.is_dir():
            raise HTTPException(status_code=422, detail="Choose an existing absolute folder")
        try:
            children = []
            for child in current.iterdir():
                try:
                    if child.is_dir() and not child.is_symlink():
                        children.append({"name": child.name, "path": str(child)})
                except OSError:
                    continue
            return {
                "path": str(current),
                "parent": str(current.parent),
                "folders": sorted(children, key=lambda c: c["name"].lower()),
            }
        except OSError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/workbench/video/choose")
    @app.post("/api/workbench/folders/choose")
    def choose_native_folder(payload: dict):
        import subprocess
        import sys

        initial = payload.get("path", "D:/")
        if not isinstance(initial, str):
            raise HTTPException(status_code=422, detail="Invalid folder path")
        kind = payload.get("kind", "folder")
        if kind not in ("folder", "video"):
            raise HTTPException(status_code=422, detail="Invalid chooser kind")
        script = """import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk()
root.withdraw()
root.attributes('-topmost', True)
try:
    if sys.argv[2] == 'video':
        path = filedialog.askopenfilename(
            parent=root, title='Open video without copying', initialdir=sys.argv[1],
            filetypes=[('Video files', '*.avi *.mp4 *.mkv *.mov *.wmv *.m4v'),
                       ('All files', '*.*')])
    else:
        path = filedialog.askdirectory(
            parent=root, title='Choose destination folder',
            initialdir=sys.argv[1], mustexist=True)
    print(path, end='')
finally:
    root.destroy()
"""
        startup = None
        if os.name == "nt":
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = 1
        try:
            result = subprocess.run(
                [sys.executable, "-B", "-c", script, initial, kind],
                startupinfo=startup,
                capture_output=True,
                text=True,
                encoding="utf-8",
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                timeout=180,
                check=True,
            )
        except (subprocess.SubprocessError, OSError) as exc:
            raise HTTPException(
                status_code=422, detail="Windows file/folder chooser unavailable"
            ) from exc
        return {"path": result.stdout.strip() or None}

    @app.post("/api/workbench/record")
    def record(payload: dict):
        if payload.get("action") == "stop":
            return action(service.stop_recording)
        if payload.get("confirmed") is not True:
            raise HTTPException(status_code=409, detail="Approve video and sidecar destinations")
        target = Path(payload.get("path", ""))
        if not target.is_absolute() or target.suffix.lower() != ".avi":
            raise HTTPException(status_code=422, detail="Choose an absolute .avi file path")

        def recording_path():
            if payload.get("auto_name") is True:
                stamp = datetime.now(timezone(timedelta(hours=7))).strftime("%d%m%Y_%H%M%S")
                return target.with_name(f"vid_{stamp}.avi")
            return target

        if payload.get("scheduled") is True:
            return action(
                lambda: service.schedule_recording(
                    recording_path,
                    float(payload.get("delay_s", 5)),
                    float(payload.get("duration_s", 60)),
                )
            )
        measured = service.state().get("acquisition_fps")
        if not measured:
            raise HTTPException(status_code=409, detail="Start Live and wait for capture FPS")
        return action(lambda: service.start_recording(recording_path(), float(measured)))

    @app.get("/api/workbench/extract/videos")
    def extract_project_videos():
        directory = root / "data/working/videos"
        return {
            "videos": [
                dict(name=p.name, path=str(p.resolve()))
                for p in sorted(directory.glob("*"))
                if p.is_file() and p.suffix.lower() in (".avi", ".mp4", ".mkv", ".mov")
            ]
        }

    @app.get("/api/workbench/extract/source")
    def extract_source_state():
        if service.extract_player is None:
            raise HTTPException(status_code=503, detail="Video inspector unavailable")
        state = service.extract_player.state()
        if state["metadata"].get("source_path"):
            state["metadata"] = {
                **state["metadata"],
                "image_name_example": extraction_frame_name(
                    state["metadata"]["source_path"], 0, "png"
                ),
            }
        return state

    @app.post("/api/workbench/extract/source")
    def extract_source(payload: dict):
        player = service.extract_player
        if player is None:
            raise HTTPException(status_code=503, detail="Video inspector unavailable")
        operation = payload.get("action", "open")
        if operation == "open":
            action(lambda: player.open_video(payload.get("path")))
        elif operation == "seek":
            action(lambda: player.seek(payload.get("index")))
        else:
            raise HTTPException(status_code=422, detail="Unknown inspector action")
        return extract_source_state()

    @app.post("/api/workbench/review")
    def review_clip(payload: dict):
        identity = payload.get("id")
        operation = payload.get("action")
        if operation in ("save", "discard"):
            if payload.get("confirmed") is not True:
                raise HTTPException(status_code=409, detail="Approve Save or Discard first")
            if operation == "save":
                path = payload.get("path")
                if not isinstance(path, str) or not path.strip():
                    raise HTTPException(status_code=422, detail="Choose a final AVI destination")
                return action(lambda: service.finish_review(identity, path))
            return action(lambda: service.finish_review(identity))
        if operation == "open":
            action(lambda: service.open_review(identity))
        else:
            action(lambda: service._review_clip(identity))
            player = service.review_player
            if operation == "play":
                last = player.state().get("frame")
                if last and last["id"] >= (player.metadata.get("total_frames") or 1) - 1:
                    action(lambda: player.seek(0))
                    player.worker.join(3)
                action(player.start)
            elif operation == "pause":
                action(player.stop)
            elif operation == "seek":
                action(lambda: player.seek(payload.get("index")))
            elif operation == "close":
                action(player.close_video)
            else:
                raise HTTPException(status_code=422, detail="Unknown review action")
        return service.review_player.state()

    @app.get("/api/workbench/settings")
    def settings():
        return action(service.settings)

    @app.post("/api/workbench/settings")
    def apply(payload: dict):
        return action(lambda: service.settings(payload))

    captures = OrderedDict()

    def encode_snapshot():
        available = tuple(service.frames)
        if not available:
            raise HTTPException(status_code=409, detail="No acquired frame")
        frame = available[-1]
        g = frame.geometry
        image = np.frombuffer(frame.pixels, np.uint8).reshape(g.height, g.width, -1)
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise HTTPException(status_code=500, detail="Snapshot encoding failed")
        return encoded.tobytes(), frame

    @app.post("/api/workbench/snapshots")
    def capture_snapshot():
        content, frame = encode_snapshot()
        identity = uuid4().hex
        captures[identity] = content
        while len(captures) > 4:
            captures.popitem(last=False)
        stamp = datetime.now(timezone(timedelta(hours=7))).strftime("%d%m%Y_%H%M%S")
        filename = f"img_{stamp}.png"
        return {
            "id": identity,
            "filename": filename,
            "url": f"/api/workbench/snapshots/{identity}",
            "width": frame.geometry.width,
            "height": frame.geometry.height,
            "frame_id": frame.stamp.sequence,
        }

    @app.get("/api/workbench/snapshots/{identity}")
    def captured_snapshot(identity: str):
        content = captures.get(identity)
        if content is None:
            raise HTTPException(status_code=404, detail="Snapshot expired; capture again")
        return Response(content, media_type="image/png")

    @app.post("/api/workbench/snapshots/save")
    def save_snapshot(payload: dict):
        if payload.get("confirmed") is not True:
            raise HTTPException(status_code=409, detail="Approve the exact save path first")
        identity, value = payload.get("id"), payload.get("path")
        content = captures.get(identity)
        if content is None:
            raise HTTPException(status_code=404, detail="Snapshot expired; capture again")
        if not isinstance(value, str) or not value.strip():
            raise HTTPException(status_code=422, detail="Provide an absolute PNG file path")
        target = Path(value)
        if not target.is_absolute() or target.suffix.lower() != ".png":
            raise HTTPException(status_code=422, detail="Use an absolute .png file path")
        try:
            if not target.parent.is_dir():
                if payload.get("create_directory") is not True:
                    raise ValueError("Approve creating the destination directory first")
                target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(content)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail="File exists; choose a new name") from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"path": str(target.resolve()), "bytes": len(content)}

    @app.get("/api/workbench/snapshot")
    def snapshot():
        available = tuple(service.frames)
        if not available:
            raise HTTPException(status_code=409, detail="No acquired frame")
        frame = available[-1]
        g = frame.geometry
        image = np.frombuffer(frame.pixels, np.uint8).reshape(g.height, g.width, -1)
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise HTTPException(status_code=500, detail="Snapshot encoding failed")
        return Response(encoded.tobytes(), media_type="image/png")

    @app.websocket("/ws/workbench/extract")
    @app.websocket("/ws/workbench/review")
    @app.websocket("/ws/workbench")
    async def stream(ws: WebSocket):
        await ws.accept()
        source_service = (
            service.review_player
            if ws.url.path.endswith("/review")
            else service.extract_player
            if ws.url.path.endswith("/extract")
            else service
        )
        if source_service is None:
            await ws.close(code=4404)
            return
        last = None
        try:
            while not app.state.stopping:
                available = tuple(source_service.frames)
                frame = available[-1] if available else None
                payload = {"state": source_service.state(frame)}
                if frame is not None and frame is not last:
                    last = frame
                    encoded = await asyncio.to_thread(encode_frame_jpeg, frame)
                    payload["image"] = base64.b64encode(encoded).decode("ascii")
                await ws.send_json(payload)
                await asyncio.sleep(0.03)
        except (WebSocketDisconnect, OSError, RuntimeError):
            return
