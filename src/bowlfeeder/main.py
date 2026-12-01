"""CLI and sole composition root; no concrete components enter the pipeline."""

import argparse
import json
import logging
import sys
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from bowlfeeder.acquisition.mindvision import MindVisionSource, load_sdk
from bowlfeeder.acquisition.synthetic import SyntheticSource
from bowlfeeder.acquisition.video_source import VideoFileSource
from bowlfeeder.application.camera_preview import preview
from bowlfeeder.application.pipeline import Pipeline
from bowlfeeder.application.recorder import JsonFormatter, LoggingEventSink
from bowlfeeder.application.runtime import ConfigurationError, RunConfig, load_config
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
from bowlfeeder.vision.tracker import IoUTracker


def compose(config: RunConfig, run_id: str, logger: logging.Logger) -> Pipeline:
    session_id = str(uuid4())
    if config.source_kind == "video" and config.video_path is not None:
        source = VideoFileSource(
            run_id,
            session_id,
            Path(config.video_path),
            max_frames=config.frames,
            fallback_fps=config.fps,
        )
    else:
        source = SyntheticSource(run_id, session_id, config.geometry, config.frames, config.fps)

    preprocessor = (
        RoiCropPreprocessor(*config.roi) if config.roi is not None else IdentityPreprocessor()
    )
    if config.model_path is not None:
        detector = YoloDetector(
            config.model_path,
            conf_threshold=config.conf_threshold,
            iou_threshold=config.iou_threshold,
        )
        tracker = IoUTracker(
            iou_threshold=config.tracker_iou_threshold,
            max_missed_frames=config.tracker_max_missed,
        )
    else:
        detector = EmptyDetector()
        tracker = EmptyTracker()

    if config.trap_zone is not None:
        x1, y1, x2, y2 = config.trap_zone
        trap_observer = ZoneTrapObserver(
            x_min=x1,
            y_min=y1,
            x_max=x2,
            y_max=y2,
            pass_direction=config.trap_direction,
            unresolved_timeout_frames=config.trap_timeout_frames,
        )
    else:
        trap_observer = DisabledTrapObserver()

    if config.passage_axis is not None and config.passage_position is not None:
        passage_observer = LinePassageObserver(
            axis=config.passage_axis,
            position=config.passage_position,
            direction=config.passage_direction,
        )
    else:
        passage_observer = DisabledPassageObserver()

    correlator = (
        TrackEventCorrelator()
        if (config.trap_zone is not None and config.passage_axis is not None)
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
        max_consecutive_timeouts=config.max_consecutive_timeouts,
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
        default=Path.cwd().parent / "mindvision/Python/mvsdk.py",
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
    args = parser.parse_args(argv)
    logger = logging.Logger("bowlfeeder")
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    try:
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
        logger.setLevel(config.log_level)
        run_id = str(uuid4())
        logger.info(
            "run_started",
            extra={
                "fields": {
                    "run_id": run_id,
                    "mode": "synthetic_smoke",
                    "effective_config": asdict(config),
                }
            },
        )
        summary = compose(config, run_id, logger).run()
        print(json.dumps({"mode": "synthetic_smoke", **asdict(summary)}, allow_nan=False))
        return 0
    except (ConfigurationError, OSError, ValueError, RuntimeError, ImportError) as exc:
        logger.error("run_failed", extra={"fields": {"error": str(exc)}})
        return 1
    except KeyboardInterrupt:
        logger.warning("run_interrupted")
        return 130
    finally:
        handler.close()
