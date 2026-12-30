"""Daily fit filenames and the shared report writer."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from report_files import stage_report as stage_report


def dated_files(directory: Path, day: date) -> tuple[Path, Path, Path]:
    suffix = day.strftime("%Y%m%d")
    return (
        directory / f"params_{suffix}.json",
        directory / f"fit_{suffix}.png",
        directory / f"fit_{suffix}.csv",
    )
