#!/usr/bin/env python3
"""Compare Heston simulations with a European call priced by Fourier inversion.

Each CSV row describes a run. The adjacent summary reports signed errors and,
for repeated runs, the root mean squared error across seeds. Each method uses
the same seeds. Errors from different time grids can also be correlated.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shlex
import statistics
import subprocess
from itertools import groupby
from operator import itemgetter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from calibrate_heston import implied_vol_from_price
from manifest_utils import ARTIFACTS_ROOT, update_run

# Preserve the identifiers, input vectors and order of the historical run.
SCENARIOS = [
    {
        "name": "base",
        "kappa": 1.5,
        "theta": 0.04,
        "sigma": 0.5,
        "rho": -0.5,
        "v0": 0.04,
        "tenor": 1.0,
    },
    {
        "name": "high_volvol",
        "kappa": 1.2,
        "theta": 0.04,
        "sigma": 0.9,
        "rho": -0.7,
        "v0": 0.04,
        "tenor": 1.0,
    },
    {
        "name": "near_feller",
        "kappa": 0.35,
        "theta": 0.04,
        "sigma": 0.9,
        "rho": -0.3,
        "v0": 0.01,
        "tenor": 0.5,
    },
]
TITLES = {
    "base": "One year, base case",
    "high_volvol": "One year, larger variance shocks",
    "near_feller": "Six months, low initial variance",
}
MARKET = (100.0, 100.0, 0.01, 0.0)
SCHEMES = (
    ("qe", "QE-M", "#086856", "o"),
    ("euler", "Clipped Euler", "#ab431b", "s"),
    ("full-truncation", "Full-truncation Euler", "#38569b", "^"),
)


def _find_quant_cli(override: str | None) -> Path:
    if override:
        path = Path(override).expanduser()
        if path.is_file():
            return path.resolve()
        raise SystemExit(f"quant_cli not found at {path}")
    root = Path(__file__).resolve().parents[1]
    candidates = [
        root / "build" / "quant_cli",
        root / "build" / "Release" / "quant_cli",
        root / "build" / "RelWithDebInfo" / "quant_cli",
        root / "build" / "Debug" / "quant_cli",
        root / "build" / "quant_cli.exe",
        root / "build" / "Release" / "quant_cli.exe",
        root / "quant_cli",
        root / "quant_cli.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SystemExit("quant_cli executable not found; pass --quant-cli")


def _run(cli, case, steps, paths, seed, scheme):
    params = [case[k] for k in ("kappa", "theta", "sigma", "rho", "v0")]
    market = (*MARKET, case["tenor"])
    cmd = [
        str(cli),
        "heston",
        *map(str, (*params, *market, paths, steps, seed)),
        "--mc",
        "--json",
        "--heston-" + scheme,
        "--rng=counter",
    ]
    completed = subprocess.run(cmd, capture_output=True, text=True)
    if completed.returncode:
        reason = completed.stderr.strip() or f"exit code {completed.returncode}"
        raise RuntimeError(
            f"{case['name']}, {scheme}, {steps} steps, {paths} pairs, seed {seed}: {reason}"
        )
    response = json.loads(completed.stdout)
    if response["scheme"] != scheme or response["rng"] != "counter":
        raise ValueError(
            "The executable did not run the requested scheme and random generator"
        )
    price, ref, se, low, high = (
        float(response[k])
        for k in ("price", "analytic", "std_error", "ci_low", "ci_high")
    )
    if not all(map(math.isfinite, (price, ref, se, low, high))) or not (
        se >= 0 and low <= price <= high
    ):
        raise ValueError("Invalid sampling output from quant_cli")
    ref_iv = implied_vol_from_price(ref, *market, True)
    reason = ""
    try:
        vol = implied_vol_from_price(price, *market, True)
    except (ValueError, ArithmeticError) as exc:
        # A noisy price can fall outside the range of invertible prices.
        # Keep it in every price statistic and report the unavailable IV.
        vol = None
        reason = str(exc)
    return dict(
        scenario=case["name"],
        scheme=scheme,
        steps=steps,
        paths=paths,
        seed=seed,
        price=price,
        std_error=se,
        ci_low=low,
        ci_high=high,
        analytic_price=ref,
        price_error=price - ref,
        model_iv=vol,
        analytic_iv=ref_iv,
        iv_error=vol - ref_iv if vol is not None else None,
        iv_failure=reason,
        cli_warning=completed.stderr.strip(),
    ), shlex.join(cmd)


def summarize(records):
    """One estimate per seed. Within-run variance is already present in the errors."""
    fields = ("scenario", "scheme", "paths", "steps")
    key = itemgetter(*fields)
    for group, chunk in groupby(sorted(records, key=key), key):
        rows = list(chunk)
        n = len(rows)
        if len({r["seed"] for r in rows}) != n:
            raise ValueError("A seed is repeated within the same comparison")
        errors = [r["price_error"] for r in rows]
        vols = [r["iv_error"] for r in rows if r["iv_error"] is not None]
        se = statistics.stdev(errors) / math.sqrt(n) if n > 1 else rows[0]["std_error"]
        yield dict(
            zip(fields, group),
            runs=n,
            runs_with_warnings=sum(bool(r.get("cli_warning")) for r in rows),
            mean_error=statistics.mean(errors),
            standard_error=se,
            rmse_price=(
                math.sqrt(statistics.mean(e**2 for e in errors)) if n > 1 else None
            ),
            missing_vols=n - len(vols),
            mean_iv_error=statistics.mean(vols) if len(vols) == n else None,
            rmse_iv=(
                math.sqrt(statistics.mean(v**2 for v in vols))
                if n > 1 and len(vols) == n
                else None
            ),
        )


def plot(summary, output):
    """Separate the direction of the error from its typical size across runs."""
    pairs = int(summary.paths.max())
    report = summary[summary.paths == pairs]
    runs = int(report.runs.iloc[0])
    steps = sorted(report.steps.unique())
    order = [scheme for scheme in SCHEMES if scheme[0] in set(report.scheme)]
    multiple = runs > 1
    rows = 2 if multiple else 1
    fig, axes = plt.subplots(
        rows,
        3,
        figsize=(12.5, 7.1 if multiple else 4.6),
        layout="constrained",
        squeeze=False,
        sharex=True,
    )
    fig.get_layout_engine().set(w_pad=0.14, h_pad=0.12, wspace=0.025)
    try:
        for j, case in enumerate(SCENARIOS):
            ax = axes[0, j]
            key = case["name"]
            ax.set_title(TITLES[key], loc="left", fontsize=10.5)
            ax.axhline(0, color="#455457", linewidth=1)
            for i, (scheme, label, color, marker) in enumerate(order):
                points = report[
                    (report.scenario == key) & (report.scheme == scheme)
                ].sort_values("steps")
                positions = [
                    x + (i - (len(order) - 1) / 2) * 0.14 for x in range(len(steps))
                ]
                ax.errorbar(
                    positions,
                    points.mean_error,
                    yerr=points.standard_error,
                    fmt=marker,
                    label=label,
                    markersize=5,
                    color=color,
                    capsize=3,
                    linewidth=1.3,
                )
                if multiple:
                    axes[1, j].plot(
                        positions,
                        points.rmse_price,
                        marker=marker,
                        markeredgecolor="white",
                        markeredgewidth=0.5,
                        markersize=6,
                        color=color,
                        linewidth=1.2,
                    )
            if multiple:
                axis = axes[1, j]
                # Use the same range in every panel. All three contracts have
                # spot and strike 100, so the units are directly comparable.
                lo, hi = report.rmse_price.min(), report.rmse_price.max()
                if lo > 0 and hi > 10 * lo:
                    from matplotlib.ticker import LogLocator, StrMethodFormatter

                    axis.set_yscale("log")
                    axis.yaxis.set_major_locator(LogLocator(subs=[1, 2, 5]))
                    axis.yaxis.set_major_formatter(StrMethodFormatter("{x:g}"))
                    axis.set_ylim(lo / 1.25, hi * 1.25)
                else:
                    axis.set_ylim(0, max(hi * 1.12, 1e-12))
            axes[-1, j].set_xticks(range(len(steps)), list(map(str, steps)))
            axes[-1, j].set_xlabel("Time steps")
        for ax in axes.flat:
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(axis="y", alpha=0.18)
        axes[0, 0].set_ylabel(
            "Mean price error" if multiple else "Simulation minus analytic price"
        )
        if multiple:
            axes[1, 0].set_ylabel(
                "Price RMSE"
                + (" (log scale)" if axes[1, 0].get_yscale() == "log" else "")
            )
        axes[0, 1].legend(
            ncols=len(order),
            loc="lower center",
            bbox_to_anchor=(0.5, 1.15),
            frameon=False,
        )
        description = (
            f"One run of {pairs:,} antithetic pairs"
            if runs == 1
            else f"{runs} runs of {pairs:,} antithetic pairs each"
        )
        fig.suptitle(
            "Heston call price errors\n"
            + description
            + (
                ". Bars show one standard error of the mean."
                if multiple
                else ". Bars show one standard error."
            ),
            fontsize=13,
        )
        fig.savefig(output, dpi=180)
    finally:
        plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quant-cli", help="Path to quant_cli")
    parser.add_argument(
        "--full-truncation",
        action="store_true",
        help="Also run Euler with full truncation. The default compares QE-M with clipped Euler.",
    )
    parser.add_argument(
        "--paths",
        type=int,
        help="Antithetic pairs per run. A single count replaces the default grid of 26,666 and 80,000.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=2025,
        help="First seed for all schemes (default 2025)",
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=1,
        help="Runs per grid point with consecutive seeds",
    )
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Omit 128 steps and the smaller default sample",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ARTIFACTS_ROOT / "heston_qe_vs_analytic.png",
        help="Price comparison figure",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=ARTIFACTS_ROOT / "heston_qe_vs_analytic.csv",
        help="Raw estimates. The summary sits beside this file.",
    )
    parser.add_argument(
        "--skip-manifest",
        action="store_true",
        help="Write only the figure and both tables",
    )
    args = parser.parse_args()
    if args.paths is not None and args.paths < 2:
        parser.error("Use at least two antithetic pairs")
    if args.repeats < 1 or not (0 < args.seed <= 2**64 - args.repeats):
        parser.error("Use at least one repeat and positive seeds below 2^64")
    cli = _find_quant_cli(args.quant_cli)
    path_grid = (
        [args.paths]
        if args.paths is not None
        else ([80_000] if args.fast else [26_666, 80_000])
    )
    step_grid = [8, 16, 32, 64] if args.fast else [8, 16, 32, 64, 128]
    seeds = range(args.seed, args.seed + args.repeats)
    summary_path = args.csv.with_name(args.csv.stem + "_summary.csv")
    paths = (args.csv, summary_path, args.output)
    if len({p.resolve() for p in paths}) != 3:
        parser.error("Choose distinct paths for the two tables and the figure")
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
    schemes = SCHEMES if args.full_truncation else SCHEMES[:2]
    records, commands = [], []
    for case in SCENARIOS:
        for n in path_grid:
            for scheme, *_ in schemes:
                for steps in step_grid:
                    for seed in seeds:
                        row, cmd = _run(cli, case, steps, n, seed, scheme)
                        records.append(row)
                        commands.append(cmd)
    summary = list(summarize(records))
    pd.DataFrame(records).to_csv(args.csv, index=False)
    table = pd.DataFrame(summary)
    table.to_csv(summary_path, index=False)
    plot(table, args.output)
    if not args.skip_manifest:
        config = dict(
            version=3,
            paths_grid=path_grid,
            seed=args.seed,
            repeats=args.repeats,
            step_grid=step_grid,
            scenarios=SCENARIOS,
            spot=MARKET[0],
            strike=MARKET[1],
            rate=MARKET[2],
            dividend=MARKET[3],
            rng="counter",
            schemes=[s[0] for s in schemes],
            antithetic=True,
        )
        digest = hashlib.sha256(
            json.dumps(config, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        update_run(
            "heston_qe_vs_analytic",
            dict(
                **config,
                config_sha256=digest,
                csv=str(args.csv),
                summary_csv=str(summary_path),
                figure=str(args.output),
                commands=commands,
                results=records,
                summary=summary,
            ),
        )
    for path in paths:
        print(f"Wrote {path}")
    warned = sum(r["runs_with_warnings"] for r in summary)
    if warned:
        print(
            f"The simulator issued warnings in {warned} of {len(records)} runs. "
            "See cli_warning in the estimates and runs_with_warnings in the summary."
        )
    missing = sum(r["missing_vols"] for r in summary)
    if missing:
        print(
            f"Could not infer volatility for {missing} runs. See iv_failure in the estimates."
        )


if __name__ == "__main__":
    main()
