"""Export accumulated event-log data as a summary report (CSV/Excel).

TODO: implement, likely reading infrastructure/storage/event_logger.py output
and using polars/openpyxl for the Excel path.
"""
from __future__ import annotations

from pathlib import Path


def export_csv(source_log_path: Path, destination_path: Path) -> None:
    raise NotImplementedError("TODO: implement CSV export/summary")


def export_excel(source_log_path: Path, destination_path: Path) -> None:
    raise NotImplementedError("TODO: implement Excel export/summary")
