import json
import subprocess
import sys
from pathlib import Path

from bowlfeeder.main import main

CONFIG = Path(__file__).resolve().parents[1] / "configs/synthetic.yaml"


def test_cli_smoke_and_structured_logs(capsys):
    assert main(["run", "--config", str(CONFIG)]) == 0
    output = capsys.readouterr()
    summary = json.loads(output.out)
    assert summary["frames"] == 10
    assert summary["mode"] == "synthetic_smoke"
    assert summary["counts"]["unknown"] == 0
    record = json.loads(output.err)
    assert record["run_id"] == summary["run_id"]
    assert "logged_at_utc" in record


def test_invalid_config_exits_nonzero(capsys, tmp_path):
    assert main(["run", "--config", str(tmp_path / "missing.yaml")]) == 1
    assert json.loads(capsys.readouterr().err)["message"] == "run_failed"


def test_module_entry_outside_repository(tmp_path):
    # Editable installation must work from an unrelated directory without sys.path hacks.
    result = subprocess.run(
        [sys.executable, "-I", "-m", "bowlfeeder", "run", "--config", str(CONFIG)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["frames"] == 10
