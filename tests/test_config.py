from pathlib import Path

import pytest

from bowlfeeder.application.runtime import ConfigurationError, load_config

EXAMPLE = Path(__file__).resolve().parents[1] / "configs/synthetic.yaml"


def test_valid_config():
    config = load_config(EXAMPLE)
    assert config.geometry.byte_count == 64 * 48 * 3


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
