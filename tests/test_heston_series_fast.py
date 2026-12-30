#!/usr/bin/env python3
from __future__ import annotations

import csv
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "scripts" / "heston_series_plot.py"
    sample = repo_root / "data" / "samples" / "spx_20240614_sample.csv"
    with tempfile.TemporaryDirectory() as tmp:
        # Change only the date of the model input. This exercises the
        # series reader without pooling contracts on different assets.
        second = Path(tmp) / "second.csv"
        second.write_text(
            sample.read_text(encoding="utf-8").replace("2024-06-14", "2024-06-17"),
            encoding="utf-8",
        )
        out_dir = Path(tmp) / "heston"
        csv_path = out_dir / "params_series.csv"
        png_path = out_dir / "params_series.png"
        cmd = [
            sys.executable,
            str(script),
            "--inputs",
            str(second),
            str(sample),
            "--metric",
            "price",
            "--fast",
            "--seed",
            "23",
            "--retries",
            "2",
            "--output-csv",
            str(csv_path),
            "--output-png",
            str(png_path),
            "--skip-manifest",
        ]
        subprocess.check_call(cmd, cwd=repo_root)

        if not csv_path.exists():
            raise FileNotFoundError(csv_path)
        if not png_path.exists():
            raise FileNotFoundError(png_path)

        with csv_path.open(newline="") as fh:
            rows = list(csv.DictReader(fh))
        if [row["date"] for row in rows] != ["2024-06-14", "2024-06-17"]:
            raise AssertionError("Expected one row per date, earliest date first")

        columns = rows[0].keys()
        required_cols = {
            "date",
            "kappa",
            "theta",
            "sigma_v",
            "rho",
            "v0",
            "rmspe_vol_pct",
        }
        missing = required_cols - set(columns)
        if missing:
            raise AssertionError(
                f"Missing columns in params_series.csv: {sorted(missing)}"
            )


if __name__ == "__main__":
    main()
