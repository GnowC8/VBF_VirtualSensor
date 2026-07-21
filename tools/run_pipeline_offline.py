"""Run the core/ pipeline on a sample video with NO GUI: read video -> YOLO ->
core/ -> print counts + write event log. This is the main evaluation tool for
the thesis (accuracy/precision-recall against ground truth) — see
docs/algorithm.md and PROJECT_SPEC.md section 3.

Deliberately independent of application/ and ui/: it loads config via
utils/config_loader.load_yaml directly, so it keeps working even while the
Qt-based services are still stubs.

TODO: implement once core/tracker.py, core/counter.py,
core/orientation_classifier.py and infrastructure/inference/yolo_engine.py
are implemented.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from utils.config_loader import load_yaml


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True, help="Path to sample video file")
    parser.add_argument(
        "--config", type=Path, default=Path("config/settings.yaml"), help="Path to settings.yaml"
    )
    args = parser.parse_args()

    load_yaml(args.config)
    raise NotImplementedError(
        "TODO: build VideoFileCamera + YoloEngine + core/ pipeline, run to completion, print counts"
    )


if __name__ == "__main__":
    raise SystemExit(main())
