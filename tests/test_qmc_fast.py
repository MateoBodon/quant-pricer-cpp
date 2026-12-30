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


def check_bounds(comparison) -> None:
    import asian_bounds as model
    import numpy as np
    from scipy.integrate import quad
    from scipy.special import ndtr

    # Two observations give a one-dimensional integral after conditioning
    # on the first price. There is no binning or reversal of increments.
    width = 0.2 / math.sqrt(2)

    def integrand(z):
        first = math.exp(width * z)
        strike = 2 / first - 1
        second = math.exp(0.01)
        if strike <= 0:
            payoff = second - strike
        else:
            d = -math.log(strike) / width
            payoff = second * ndtr(d + width) - strike * ndtr(d)
        return first * payoff * math.exp(-z * z / 2) / math.sqrt(2 * math.pi)

    direct = (
        50 * math.exp(-0.02) * quad(integrand, -12, 12, epsabs=1e-13, epsrel=1e-13)[0]
    )
    a, b = model.bounds(1, 128)
    assert (
        a == b
        and abs(a - comparison.black_scholes_call(comparison.MarketSpec())) < 1e-12
    )
    lo, hi = model.bounds(2, 256)
    assert lo < direct < hi and hi - lo < 7e-5
    # The final bin has mass 0.3 and mean 3. Its contribution above 2 is
    # 0.3, regardless of how much probability lies in the first two bins.
    cuts = np.array([1.0, 2.0])
    p = np.array([0.2, 0.5, 0.3])
    m = np.array([0.1, 0.7, 0.9])
    nodes, weights, extra = model._compress(cuts, p, m, True)
    np.testing.assert_allclose(weights, [0.1, 0.4, 0.5], rtol=0, atol=1e-14)
    assert abs(extra - 0.3) < 1e-14 and abs(weights @ nodes + extra - m.sum()) < 1e-14
    nodes, weights, extra = model._compress(cuts, p, m, False)
    np.testing.assert_allclose(nodes, [0.5, 1.4, 3.0])
    assert extra == 0
    # The nearest possible reference can be an interior point.
    assert model.rmse_range(2.0, 0.0, 3, 1.0, 4.0) == (0.0, 2.0)
    assert model.rmse_range(2.0, 0.0, 3, 3.0, 4.0) == (1.0, 2.0)
    for market, n in (
        (comparison.MarketSpec(spot=99), 12),
        (comparison.MarketSpec(), 64),
    ):
        try:
            comparison.asian_reference(market, n)
        except ValueError:
            pass
        else:
            raise AssertionError("Attached a reference for a different contract")
    if len(sys.argv) > 1:
        native = subprocess.check_output([sys.argv[1]], text=True)
        rows = model._samples(io.StringIO(native))
        assert len(rows) == 16
        # A coarse calculation still distinguishes these contracts and
        # catches an extra fixing at inception (about 0.079 price units).
        low, high = model.bounds(64, 128)
        assert 5.10 < low < 5.112466 < high < 5.13
        for column in zip(*rows):
            assert low - 0.01 < sum(column) / len(column) < high + 0.01
        for invalid in [
            native[:-1].rsplit("\n", 1)[0],
            native.replace("\n1,", "\n2,", 1),
            native + "17,1,nan\n",
        ]:
            try:
                model._samples(io.StringIO(invalid))
            except ValueError:
                pass
            else:
                raise AssertionError("Accepted an incomplete or invalid run")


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

        check_bounds(comparison)
        reference = 8.916037278572539
        for row in measured:
            kind = row["payoff"]
            low, high = float(row["reference_low"]), float(row["reference_high"])
            if kind == "asian":
                assert not row["price_rmse"] and not row["reference_price"]
                assert low < 5.37808634 < high and high - low < 4e-5
            else:
                assert low == high == float(row["reference_price"])
                assert math.isclose(low, reference, abs_tol=2e-14, rel_tol=0.0)
            n = int(row["paths"])
            base = 101 + [256, 512, 1024, 2048].index(n) * 199
            prices = [
                comparison.estimator(
                    comparison.MarketSpec(),
                    n,
                    row["method"],
                    base + j * 991,
                    kind,
                    12 if kind == "asian" else 1,
                )
                for j in range(6)
            ]
            mean = sum(prices) / len(prices)
            candidates = [low, high]
            if low <= mean <= high:
                candidates.append(mean)
            errors = [
                math.sqrt(sum((x - ref) ** 2 for x in prices) / len(prices))
                for ref in candidates
            ]
            assert math.isclose(
                float(row["price_rmse_low"]), min(errors), rel_tol=1e-10, abs_tol=3e-14
            )
            assert math.isclose(
                float(row["price_rmse_high"]), max(errors), rel_tol=1e-10, abs_tol=3e-14
            )
            if kind == "call":
                assert math.isclose(
                    float(row["price_rmse"]), min(errors), rel_tol=1e-10, abs_tol=3e-14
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
            raise AssertionError("The pricing error figure is missing")
        manifest = json.loads(manifest_path.read_text())
        qmc_entry = manifest["runs"].get("qmc_vs_prng_equal_time")
        if not qmc_entry:
            raise AssertionError("Manifest missing qmc_vs_prng_equal_time entry")
        ref = qmc_entry["asian_reference"]
        assert (
            ref["settings"]["fixings"] == 12
            and ref["settings"]["include_spot"] is False
        )
        assert ref["low"] == float(measured[-1]["reference_low"])
        assert ref["high"] == float(measured[-1]["reference_high"])
        settings = json.dumps(ref["settings"], sort_keys=True, allow_nan=False).encode()
        assert hashlib.sha256(settings).hexdigest() == ref["sha256"]
        assert qmc_entry["figure_statistic"] == "run_price_rmse_upper"
        assert {Path(s["path"]).as_posix() for s in qmc_entry["inputs"]} == {
            "scripts/asian_bounds.py",
            "scripts/qmc_vs_prng_equal_time.py",
        }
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
