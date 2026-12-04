"""CLI and sole composition root; no concrete components enter the pipeline."""

import argparse
import json
import logging
import os
import sys
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from bowlfeeder.acquisition.mindvision import MindVisionSource, discover_cameras, load_sdk
from bowlfeeder.acquisition.synthetic import SyntheticSource
from bowlfeeder.acquisition.video_source import VideoFileSource, VideoRecorder
from bowlfeeder.application.camera_preview import preview
from bowlfeeder.application.pipeline import Pipeline
from bowlfeeder.application.recorder import JsonFormatter, LoggingEventSink
from bowlfeeder.application.runtime import (
    ConfigurationError,
    DetectorConfig,
    MindVisionSourceConfig,
    RunConfig,
    SyntheticSourceConfig,
    VideoSourceConfig,
    VisionConfig,
    load_config,
)
from bowlfeeder.core.interfaces import RunControl, StepObserver
from bowlfeeder.core.models import PixelFormat
from bowlfeeder.sensing.observers import (
    LinePassageObserver,
    TrackEventCorrelator,
    ZoneTrapObserver,
)
from bowlfeeder.sensing.smoke import (
    DisabledCorrelator,
    DisabledPassageObserver,
    DisabledTrapObserver,
)
from bowlfeeder.sensing.virtual_sensor import VirtualSensor
from bowlfeeder.vision.detector import YoloDetector
from bowlfeeder.vision.preprocessor import RoiCropPreprocessor
from bowlfeeder.vision.smoke import EmptyDetector, EmptyTracker, IdentityPreprocessor
from bowlfeeder.vision.template import TemplateDetector
from bowlfeeder.vision.tracker import IoUTracker


def compose(
    config: RunConfig,
    run_id: str,
    logger: logging.Logger,
    step_observer: StepObserver | None = None,
    run_control: RunControl | None = None,
    source_override=None,
) -> Pipeline:
    session_id = str(uuid4())
    src_cfg = config.source
    if source_override is not None:
        source = source_override
    elif isinstance(src_cfg, VideoSourceConfig):
        source = VideoFileSource(
            run_id,
            session_id,
            Path(src_cfg.path),
            max_frames=src_cfg.max_frames,
            fallback_fps=src_cfg.fallback_fps,
        )
    elif isinstance(src_cfg, MindVisionSourceConfig):
        sdk = load_sdk(
            Path(src_cfg.sdk_path),
            Path(src_cfg.dll_dir) if src_cfg.dll_dir is not None else None,
        )
        source = MindVisionSource(
            sdk,
            camera_index=src_cfg.camera_index,
            timeout_ms=src_cfg.timeout_ms,
            exposure_us=src_cfg.exposure_us,
            run_id=run_id,
            max_frames=src_cfg.max_frames,
        )
    elif isinstance(src_cfg, SyntheticSourceConfig):
        source = SyntheticSource(run_id, session_id, src_cfg.geometry, src_cfg.frames, src_cfg.fps)
    else:
        raise ConfigurationError(f"Unsupported source configuration: {type(src_cfg).__name__}")

    roi_cfg = config.vision.roi
    preprocessor = (
        RoiCropPreprocessor(roi_cfg.x_min, roi_cfg.y_min, roi_cfg.x_max, roi_cfg.y_max)
        if roi_cfg is not None
        else IdentityPreprocessor()
    )
    det_cfg = config.vision.detector
    if det_cfg is not None:
        trk_cfg = config.vision.tracker
        detector_type = TemplateDetector if det_cfg.kind == "template" else YoloDetector
        detector = detector_type(
            det_cfg.model_path,
            conf_threshold=det_cfg.conf_threshold,
            iou_threshold=det_cfg.iou_threshold,
        )
        tracker = IoUTracker(
            iou_threshold=trk_cfg.iou_threshold,
            max_missed_frames=trk_cfg.max_missed_frames,
        )
    else:
        detector = EmptyDetector()
        tracker = EmptyTracker()

    trap_cfg = config.sensing.trap
    if trap_cfg is not None:
        trap_observer = ZoneTrapObserver(
            x_min=trap_cfg.x_min,
            y_min=trap_cfg.y_min,
            x_max=trap_cfg.x_max,
            y_max=trap_cfg.y_max,
            pass_direction=trap_cfg.direction,
            unresolved_timeout_frames=trap_cfg.timeout_frames,
        )
    else:
        trap_observer = DisabledTrapObserver()

    passage_cfg = config.sensing.passage
    if passage_cfg is not None:
        passage_observer = LinePassageObserver(
            axis=passage_cfg.axis,
            position=passage_cfg.position,
            direction=passage_cfg.direction,
        )
    else:
        passage_observer = DisabledPassageObserver()

    correlator = (
        TrackEventCorrelator()
        if (trap_cfg is not None and passage_cfg is not None)
        else DisabledCorrelator()
    )

    return Pipeline(
        run_id=run_id,
        source=source,
        preprocessor=preprocessor,
        detector=detector,
        tracker=tracker,
        trap_observer=trap_observer,
        passage_observer=passage_observer,
        correlator=correlator,
        sensor=VirtualSensor(run_id),
        sink=LoggingEventSink(logger),
        max_consecutive_timeouts=config.runtime.max_consecutive_timeouts,
        step_observer=step_observer,
        run_control=run_control,
    )


def create_workbench():
    from bowlfeeder.application.acquisition_service import AcquisitionService
    from bowlfeeder.vision.annotation_assist import SAMBoxProposer, SeedLearning

    def camera(index):
        path = Path(__file__).resolve().parents[2] / "sdk/mindvision/Python/mvsdk.py"
        return MindVisionSource(load_sdk(path), camera_index=index)

    def video(path):
        return VideoFileSource(str(uuid4()), str(uuid4()), Path(path))

    def pipeline(source, lease, observer):
        config = RunConfig(source=SyntheticSourceConfig(320, 240, PixelFormat.BGR8, 1, 30))
        if observer.inference:
            from bowlfeeder.vision.annotation_assist import seed_runtime

            service.annotation_assist.unload_locked()
            seed_runtime(model_root / "runtime")
            config = RunConfig(
                source=VideoSourceConfig(str(source._path))
                if observer.mode == "offline"
                else MindVisionSourceConfig(
                    str(Path(__file__).resolve().parents[2] / "sdk/mindvision/Python/mvsdk.py")
                ),
                vision=VisionConfig(
                    detector=DetectorConfig(
                        model_path=observer.inference["path"],
                        conf_threshold=observer.inference["confidence"],
                    )
                ),
            )
        return compose(
            config,
            source._run_id,
            logging.getLogger("workbench"),
            observer,
            observer,
            source_override=lease,
        )

    service = AcquisitionService(camera_discovery, camera, video, pipeline, VideoRecorder)
    player = AcquisitionService(None, None, video, pipeline)
    root = Path(__file__).resolve().parents[2] / "data/working/temp_draft/videos"
    service.attach_review_storage(root, player)
    service.extract_player = AcquisitionService(None, None, video, pipeline)
    model_root = Path(__file__).resolve().parents[2] / "models/annotation"
    service.annotation_assist = SAMBoxProposer(model_root / "sam2.1_t.pt", model_root / "runtime")
    service.seed_learning = SeedLearning(
        Path(__file__).resolve().parents[2], service.annotation_assist
    )
    service.inference_lock = service.annotation_assist.lock
    return service


def camera_discovery():
    path = Path(__file__).resolve().parents[2] / "sdk/mindvision/Python/mvsdk.py"
    return {"sdk_path": str(path), "devices": discover_cameras(load_sdk(path))}


def create_ui_app():
    """Factory for uvicorn --reload; keeps bowlfeeder.ui decoupled from main."""
    from bowlfeeder.ui.server import create_app

    output_env = os.environ.get("BOWLFEEDER_UI_OUTPUT_DIR")
    repo_env = os.environ.get("BOWLFEEDER_UI_REPO_DIR")
    return create_app(
        pipeline_factory=compose,
        camera_discovery=camera_discovery,
        workbench_factory=create_workbench,
        output_root=Path(output_env) if output_env else None,
        repo_root=Path(repo_env) if repo_env else Path.cwd(),
        dev_reload=os.environ.get("BOWLFEEDER_UI_DEV") == "1",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bowlfeeder Phase 1 synthetic foundation")
    parser.add_argument("--version", action="version", version=version("bowlfeeder"))
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser(
        "validate-config", help="Validate YAML without starting a source"
    )
    validate.add_argument("path", type=Path)
    run = commands.add_parser("run", help="Run the synthetic smoke pipeline (no real detection)")
    run.add_argument("--config", type=Path, required=True)
    camera = commands.add_parser("camera", help="Read directly from the MindVision SDK")
    camera.add_argument(
        "--sdk-path",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "sdk/mindvision/Python/mvsdk.py",
        help="Path to the official mvsdk.py binding",
    )
    camera.add_argument("--dll-dir", type=Path, help="Optional SDK DLL directory")
    camera.add_argument("--list", action="store_true", help="List cameras without opening")
    camera.add_argument("--camera-index", type=int, default=0)
    camera.add_argument("--timeout-ms", type=int, default=1000)
    camera.add_argument("--max-timeouts", type=int, default=5)
    camera.add_argument(
        "--exposure-us", type=float, help="Manual exposure; otherwise retain camera setting"
    )
    camera.add_argument(
        "--frames", type=int, default=0, help="Stop after N frames; 0 runs until Q/Esc or Ctrl+C"
    )
    camera.add_argument("--headless", action="store_true", help="Read without displaying a window")
    ui = commands.add_parser("ui", help="Start the local web UI server")
    ui.add_argument("--host", default="127.0.0.1")
    ui.add_argument("--port", type=int, default=8000)
    ui.add_argument("--output-dir", type=Path, default=None)
    ui.add_argument(
        "--reload",
        action="store_true",
        help="Auto-reload server and browser on source or static UI edits",
    )
    args = parser.parse_args(argv)
    logger = logging.Logger("bowlfeeder")
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    try:
        if args.command == "ui":
            from bowlfeeder.ui.server import run_server

            if args.reload:
                os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
                os.environ["BOWLFEEDER_UI_DEV"] = "1"
                os.environ["BOWLFEEDER_UI_REPO_DIR"] = str(Path.cwd())
                if args.output_dir is not None:
                    os.environ["BOWLFEEDER_UI_OUTPUT_DIR"] = str(args.output_dir)
            run_server(
                pipeline_factory=compose,
                camera_discovery=camera_discovery,
                workbench_factory=create_workbench,
                host=args.host,
                port=args.port,
                output_root=args.output_dir,
                repo_root=Path.cwd(),
                reload=args.reload,
                reload_app_factory="bowlfeeder.main:create_ui_app",
                reload_dirs=[str(Path(__file__).resolve().parent)],
            )
            return 0
        if args.command == "camera":
            logger.setLevel(logging.INFO)
            sdk = load_sdk(args.sdk_path, args.dll_dir)
            try:
                if args.list:
                    print(
                        json.dumps(
                            [
                                {
                                    "index": i,
                                    "name": device.GetFriendlyName(),
                                    "port": device.GetPortType(),
                                }
                                for i, device in enumerate(sdk.CameraEnumerateDevice())
                            ]
                        )
                    )
                    return 0
                source = MindVisionSource(
                    sdk,
                    camera_index=args.camera_index,
                    timeout_ms=args.timeout_ms,
                    exposure_us=args.exposure_us,
                )
                print(
                    json.dumps(
                        preview(
                            source,
                            frames=args.frames,
                            headless=args.headless,
                            max_timeouts=args.max_timeouts,
                            logger=logger,
                        )
                    )
                )
                return 0
            except sdk.CameraException as exc:
                raise RuntimeError(f"MindVision SDK error {exc.error_code}: {exc.message}") from exc
        config = load_config(args.path if args.command == "validate-config" else args.config)
        if args.command == "validate-config":
            print(json.dumps({"valid": True, "config": asdict(config)}))
            return 0
        logger.setLevel(config.logging.level)
        run_id = str(uuid4())
        mode = config.source.kind
        logger.info(
            "run_started",
            extra={
                "fields": {
                    "run_id": run_id,
                    "mode": mode,
                    "effective_config": asdict(config),
                }
            },
        )
        summary = compose(config, run_id, logger).run()
        print(json.dumps({"mode": mode, **asdict(summary)}, allow_nan=False))
        return 0
    except (ConfigurationError, OSError, ValueError, RuntimeError, ImportError) as exc:
        logger.error("run_failed", extra={"fields": {"error": str(exc)}})
        return 1
    except KeyboardInterrupt:
        logger.warning("run_interrupted")
        return 130
    finally:
        handler.close()
