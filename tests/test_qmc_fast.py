#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        png_path = tmp_dir / "qmc_plot.png"
        csv_path = tmp_dir / "qmc_summary.csv"
        manifest_path = tmp_dir / "manifest.json"
        env = dict(os.environ)
        env["QUANT_MANIFEST_PATH"] = str(manifest_path)
        cmd = [
            sys.executable,
            str(repo_root / "scripts" / "qmc_vs_prng_equal_time.py"),
            "--fast",
            "--seed",
            "101",
            "--output",
            str(png_path),
            "--csv",
            str(csv_path),
        ]
        subprocess.check_call(cmd, cwd=repo_root, env=env)

        if not csv_path.exists():
            raise AssertionError("QMC vs PRNG CSV was not created")
        with csv_path.open(newline="") as fh:
            rows = list(csv.DictReader(fh))
        if len(rows) <= 5:
            raise AssertionError("Expected >5 rows in QMC vs PRNG CSV")
        required = {
            "time_seconds",
            "paths_prng",
            "paths_qmc",
            "rmse_prng",
            "rmse_qmc",
            "rmse_ratio",
            "payoff",
        }
        missing = required - set(rows[0].keys())
        if missing:
            raise AssertionError(
                f"Missing columns in QMC vs PRNG CSV: {sorted(missing)}"
            )

        if any(row["statistic"] != "projected_standard_deviation" for row in rows):
            raise AssertionError("The budget rows are projections")
        with (tmp_dir / "qmc_summary_measurements.csv").open(newline="") as fh:
            measured = list(csv.DictReader(fh))
        expected = {
            (k, m, n)
            for k in ("call", "asian")
            for m in ("prng", "qmc")
            for n in (256, 512, 1024, 2048)
        }
        if (
            len(measured) != len(expected)
            or {(row["payoff"], row["method"], int(row["paths"])) for row in measured}
            != expected
        ):
            raise AssertionError("The chart needs every measured path count")
        for row in measured:
            if int(row["replicates"]) != 6 or not (
                float(row["sd_price"]) > 0 and float(row["seconds_per_run"]) > 0
            ):
                raise AssertionError("Invalid sample count, price spread or timing")
        # Recalculate the RMS error directly from the individual prices.
        # Check it against the generator's sample-variance decomposition.
        sys.path.insert(0, str(repo_root / "scripts"))
        import qmc_vs_prng_equal_time as comparison

        reference = 8.916037278572539
        for row in measured:
            if row["payoff"] == "asian":
                assert not row["price_rmse"] and not row["reference_price"]
                continue
            assert math.isclose(
                float(row["reference_price"]), reference, abs_tol=2e-14, rel_tol=0.0
            )
            n = int(row["paths"])
            base = 101 + [256, 512, 1024, 2048].index(n) * 199
            prices = [
                comparison.estimator(
                    comparison.MarketSpec(), n, row["method"], base + j * 991, "call", 1
                )
                for j in range(6)
            ]
            error = math.sqrt(sum((x - reference) ** 2 for x in prices) / len(prices))
            assert math.isclose(
                float(row["price_rmse"]), error, rel_tol=1e-10, abs_tol=3e-14
            )
        # A set of identical estimates can have zero dispersion and a large error.
        assert comparison.pricing_error(9.0, 0.0, 10.0, 6) == 1.0
        # A late error must leave both tables, the plot and the prior
        # manifest together. Stop after the measured table is ready.
        files = [
            csv_path,
            tmp_dir / "qmc_summary_measurements.csv",
            png_path,
            manifest_path,
        ]
        before = [hashlib.sha256(p.read_bytes()).digest() for p in files]
        import report_files

        with patch.object(report_files, "MANIFEST_PATH", manifest_path), patch.object(
            comparison, "MANIFEST_PATH", manifest_path
        ), patch.object(
            comparison, "dispersion_over_replicates", return_value=(0.5, 8.5, 0.01)
        ), patch.object(
            comparison.plt.Figure, "savefig", side_effect=OSError("plot unavailable")
        ), redirect_stderr(
            io.StringIO()
        ) as log:
            try:
                comparison.main(cmd[2:])
            except SystemExit as failure:
                assert failure.code == 2 and "plot unavailable" in log.getvalue()
            else:
                raise AssertionError("The writer accepted a missing figure")
        assert [hashlib.sha256(p.read_bytes()).digest() for p in files] == before
        assert not list(tmp_dir.glob(".report-*"))

        if not png_path.is_file():
            raise AssertionError("The measured dispersion figure is missing")
        manifest = json.loads(manifest_path.read_text())
        qmc_entry = manifest["runs"].get("qmc_vs_prng_equal_time")
        if not qmc_entry:
            raise AssertionError("Manifest missing qmc_vs_prng_equal_time entry")
        seed = qmc_entry.get("seed")
        if seed != 101:
            raise AssertionError(
                f"Expected qmc_vs_prng_equal_time seed 101, found {seed}"
            )
        if qmc_entry.get("csv_rows", 0) <= 5:
            raise AssertionError(
                "Manifest qmc_vs_prng_equal_time entry reports insufficient csv_rows"
            )
        if "command" not in qmc_entry:
            raise AssertionError(
                "Manifest qmc_vs_prng_equal_time entry missing command"
            )


if __name__ == "__main__":
    main()
