import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECKS = runpy.run_path(str(ROOT / "tools/check_boundaries.py"))


def test_repository_boundaries():
    assert CHECKS["check_repository"](ROOT) == []


@pytest.mark.parametrize(
    "source,module,is_package",
    [
        ("import cv2", "bowlfeeder.core.models", False),
        (
            "from bowlfeeder.acquisition.synthetic import SyntheticSource",
            "bowlfeeder.application.pipeline",
            False,
        ),
        ("from ..acquisition import synthetic", "bowlfeeder.sensing.observer", False),
        ("import infrastructure.camera", "bowlfeeder.acquisition.camera", False),
        ("import bowlvision.domain", "bowlfeeder.core.models", False),
        ("import yaml", "bowlfeeder.core.models", False),
        ("import sys; sys.path.append('src')", "bowlfeeder.main", False),
        ("import logging", "bowlfeeder", True),
    ],
)
def test_forbidden_boundaries(source, module, is_package):
    assert CHECKS["check_source"](source, module, is_package)


def test_relative_core_and_configuration_yaml_are_allowed():
    assert not CHECKS["check_source"](
        "from .models import FramePacket", "bowlfeeder.core.interfaces"
    )
    assert not CHECKS["check_source"]("import yaml", "bowlfeeder.application.runtime")


def test_cycle_detection(tmp_path):
    package = tmp_path / "src/bowlfeeder/core"
    package.mkdir(parents=True)
    (package / "a.py").write_text("from .b import value", encoding="utf-8")
    (package / "b.py").write_text("from .a import value", encoding="utf-8")
    assert any("cycle" in error for error in CHECKS["check_repository"](tmp_path))
