#!/usr/bin/env python3
from __future__ import annotations

import csv
import math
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


def test_likelihood_ratio() -> None:
    """Integrate the actual path weights against the normal density."""
    import numpy as np

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    try:
        import greeks_reliability as gr
    finally:
        sys.path.pop(0)

    # At z = 1 the squared-score term z² − 1 vanishes. The derivative
    # of the 1/spot factor still contributes to gamma.
    atm = gr.McSpec()
    gamma = gr._gamma_lr(np.ones(1), np.ones(1), atm, 1.0)
    np.testing.assert_allclose(
        gamma, -1 / (atm.spot**2 * atm.vol * math.sqrt(atm.time))
    )

    # Integrate only the in-the-money half-line so the kink is at an
    # endpoint. Truncating at 12 standard deviations is negligible here.
    nodes, weights = np.polynomial.legendre.leggauss(48)
    for spec in (atm, gr.McSpec(spot=92.0, strike=105.0, dividend=0.02, time=1.25)):
        scale = spec.vol * math.sqrt(spec.time)
        drift = (spec.rate - spec.dividend - 0.5 * spec.vol**2) * spec.time
        cutoff = (math.log(spec.strike / spec.spot) - drift) / scale
        half = (12 - cutoff) / 2
        z = cutoff + half * (nodes + 1)
        mass = half * weights * np.exp(-0.5 * z**2) / math.sqrt(2 * math.pi)
        payoff = spec.spot * np.exp(drift + scale * z) - spec.strike
        discount = math.exp(-spec.rate * spec.time)
        target = gr._analytic(spec)
        delta = gr._delta_lr(payoff, z, spec, discount)
        gamma = gr._gamma_lr(payoff, z, spec, discount)
        np.testing.assert_allclose(mass @ delta, target["delta"], rtol=1e-11)
        np.testing.assert_allclose(mass @ gamma, target["gamma"], rtol=1e-11)


def main() -> None:
    test_reported_intervals()
    test_likelihood_ratio()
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
        single = subprocess.run(
            [*cmd, "--paths", "1"],
            cwd=repo_root,
            text=True,
            capture_output=True,
            check=False,
        )
        if single.returncode == 0 or "two paths" not in single.stderr:
            raise AssertionError("One path cannot give a sample standard error")
        repeated = subprocess.run(
            [*cmd, "--paths", "1000", "1000"],
            cwd=repo_root,
            text=True,
            capture_output=True,
            check=False,
        )
        if repeated.returncode == 0 or "only once" not in repeated.stderr:
            raise AssertionError("Two results would share the same point on the chart")
        if csv_path.exists() or png_path.exists():
            raise AssertionError("Invalid path count left a report behind")
        subprocess.check_call(cmd, cwd=repo_root)

        if not csv_path.exists():
            raise FileNotFoundError(csv_path)
        if not png_path.exists():
            raise FileNotFoundError(png_path)

        with csv_path.open(newline="") as fh:
            rows = list(csv.DictReader(fh))
        required = {"delta_pathwise", "delta_lr", "delta_fd", "gamma_lr", "gamma_fd"}
        expected = {(n, m) for n in (1000, 2000, 5000, 10000, 20000) for m in required}
        if (
            len(rows) != len(expected)
            or {(int(r["N"]), r["method"]) for r in rows} != expected
        ):
            raise AssertionError("Unexpected estimator or path grid in the CSV")
        for row in rows:
            if not all(
                math.isfinite(float(row[k]))
                for k in ("estimate", "std_error", "variance")
            ):
                raise AssertionError("Nonfinite estimator output")


if __name__ == "__main__":
    main()
