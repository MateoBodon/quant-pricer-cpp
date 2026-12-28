#!/usr/bin/env python3
from __future__ import annotations

import csv
import subprocess
import sys
import tempfile
from pathlib import Path


def test_reported_intervals() -> None:
    """Inspect the rendered line coordinates, not an inferred multiple of SE."""
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    try:
        import mc_greeks_ci as ci
    finally:
        sys.path.pop(0)

    with (root / "docs/artifacts/mc_greeks_ci.csv").open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    keys = ("delta", "vega", "gamma_lrm", "gamma_pathwise", "theta")
    if [row["greek"] for row in rows] != list(ci._GREEKS.values()):
        raise AssertionError("Unexpected recorded Greek rows")
    stats = {
        key: {
            "value": float(row["estimate"]),
            "std_error": float(row["std_error"]),
            "ci_low": float(row["ci_low"]),
            "ci_high": float(row["ci_high"]),
        }
        for key, row in zip(keys, rows)
    }
    result = {"price": 1, "std_error": 0, "ci_low": 1, "ci_high": 1, "greeks": stats}
    frame = ci.pd.DataFrame(ci._records(result))
    fig = ci._plot_intervals(frame, paths=100_000, seed=2025)
    try:
        intervals = [
            tuple(segment[:, 0])
            for ax in fig.axes
            for segment in ax.collections[0].get_segments()
        ]
        centers = [x for ax in fig.axes for x in ax.lines[0].get_xdata()]
        expected = [(float(row["ci_low"]), float(row["ci_high"])) for row in rows]
        if (
            len(fig.axes) != 4
            or intervals != expected
            or centers != list(frame["estimate"])
        ):
            raise AssertionError("Chart differs from the recorded intervals")
    finally:
        ci.plt.close(fig)

    delta = stats["delta"]
    for invalid in (
        None,
        {},
        {k: v for k, v in delta.items() if k != "ci_high"},
        dict(delta, std_error=-1),
        dict(delta, ci_low=delta["value"] + 1),
        dict(delta, ci_high=delta["value"] - 1),
        dict(delta, ci_high=float("inf")),
        dict(delta, value=float("nan")),
        dict(delta, std_error=False),
    ):
        try:
            ci._records(dict(result, greeks=dict(stats, delta=invalid)))
        except ValueError:
            continue
        raise AssertionError("Invalid statistic was accepted")


def main() -> None:
    test_reported_intervals()
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "scripts" / "greeks_reliability.py"
    with tempfile.TemporaryDirectory() as tmp:
        out_dir = Path(tmp)
        csv_path = out_dir / "greeks_reliability.csv"
        png_path = out_dir / "greeks_reliability.png"
        cmd = [
            sys.executable,
            str(script),
            "--fast",
            "--seed",
            "1337",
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
        if len(rows) <= 5:
            raise AssertionError("Expected >5 rows in greeks_reliability.csv")

        methods = {row["method"] for row in rows}
        required = {"delta_pathwise", "delta_lr", "delta_fd", "gamma_lr", "gamma_fd"}
        missing = required - methods
        if missing:
            raise AssertionError(
                f"Estimator methods missing from CSV: {sorted(missing)}"
            )


if __name__ == "__main__":
    main()
