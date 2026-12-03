from pathlib import Path

import pytest

from bowlfeeder.application.runtime import ConfigurationError, load_config

EXAMPLE = Path(__file__).resolve().parents[1] / "configs/synthetic.yaml"


def test_valid_config():
    config = load_config(EXAMPLE)
    assert config.source.kind == "synthetic"
    assert config.source.geometry.byte_count == 64 * 48 * 3


def test_v2_mindvision_and_post_roi_bounds_validation(tmp_path):
    mv_cfg = tmp_path / "mv.yaml"
    mv_cfg.write_text(
        "\n".join(
            [
                "schema_version: 2",
                "source:",
                "  kind: mindvision",
                "  sdk_path: mvsdk.py",
                "  max_frames: 5",
                "vision:",
                "  roi: {x_min: 10, y_min: 10, x_max: 110, y_max: 110}",
                "sensing:",
                "  passage: {axis: x, position: 80.0, direction: forward}",
                "runtime: {max_consecutive_timeouts: 3}",
                "logging: {level: INFO}",
            ]
        ),
        encoding="utf-8",
    )
    cfg = load_config(mv_cfg)
    assert cfg.source.kind == "mindvision"
    assert cfg.vision.roi is not None and cfg.vision.roi.width == 100

    bad_cfg = tmp_path / "bad_roi_bounds.yaml"
    bad_cfg.write_text(
        mv_cfg.read_text().replace("position: 80.0", "position: 120.0"), encoding="utf-8"
    )
    with pytest.raises(ConfigurationError, match="post-ROI analysis frame"):
        load_config(bad_cfg)


@pytest.mark.parametrize(
    "before,after",
    [
        ("frames: 10", "frames: true"),
        ("fps: 30.0", "fps: .nan"),
        ("fps: 30.0", "fps: 0"),
        ("kind: synthetic", "kind: mindvision"),
        ("width: 64", "width: 64\n  width: 2"),
        ("height: 48", "heigth: 48"),
        ("schema_version: 1", "schema_version: true"),
    ],
)
def test_config_rejects_ambiguous_or_unsupported_input(tmp_path, before, after):
    path = tmp_path / "bad.yaml"
    path.write_text(EXAMPLE.read_text().replace(before, after), encoding="utf-8")
    with pytest.raises(ConfigurationError):
        load_config(path)


def test_yaml_cannot_execute_python(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text("!!python/object/apply:os.system ['echo unsafe']", encoding="utf-8")
    with pytest.raises(ConfigurationError):
        load_config(path)


def test_memory_config_rejects_duplicate_keys_without_disk():
    import pytest

    from bowlfeeder.application.runtime import ConfigurationError, load_config_text

    with pytest.raises(ConfigurationError):
        load_config_text("schema_version: 2\nschema_version: 2\n")
