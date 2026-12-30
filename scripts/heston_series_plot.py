#!/usr/bin/env python3
"""Compare Heston parameters across valuation dates and plot the fit errors.

Supply one normalized CSV per valuation date. All files must refer to the
same underlying for a meaningful comparison. The schema contains no ticker,
so check this before fitting. This command defaults to volatility loss.

For up to three dates, the figure lists estimates and marks parameters
at the optimizer bounds. Longer series show each date as a point. The
volatility RMSE is unweighted and measured in percentage points. The CSV
also reports the relative error as a percentage (rmspe_vol_pct).

For example, with a local directory named surfaces,
    python scripts/heston_series_plot.py --input-dir surfaces --pattern '*.csv' \
        --output-csv results/series.csv --output-png results/series.png --skip-manifest

Use a fresh output directory. A later fit can fail after earlier dates
have written their individual results. Check for a successful exit before
using the combined series.
"""
from __future__ import annotations

import argparse
import math
import shlex
import sys
from pathlib import Path
from typing import List

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from calibrate_heston import (
    _LOWER,
    _UPPER,
    CalibrationConfig,
    calibrate_surface,
    save_calibration_outputs,
)
from calibrate_heston_series import resolve_inputs
from manifest_utils import ARTIFACTS_ROOT, describe_inputs, update_run


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Generate Heston parameter series plot and CSV."
    )
    ap.add_argument(
        "--inputs",
        nargs="*",
        default=[],
        help="Explicit list of normalized surfaces (date inferred from contents).",
    )
    ap.add_argument(
        "--pattern",
        default="spx_*.csv",
        help="Glob pattern (relative to --input-dir) when --inputs is empty.",
    )
    ap.add_argument(
        "--input-dir",
        default="data/normalized",
        help="Directory to search when using --pattern.",
    )
    ap.add_argument(
        "--output-csv",
        default=str(ARTIFACTS_ROOT / "heston" / "params_series.csv"),
        help="Destination CSV collecting per-date parameters.",
    )
    ap.add_argument(
        "--output-png",
        default=str(ARTIFACTS_ROOT / "heston" / "params_series.png"),
        help="Destination PNG summarising the parameter series.",
    )
    ap.add_argument(
        "--metric",
        choices=["price", "vol"],
        default="vol",
        help="Calibration error metric.",
    )
    ap.add_argument(
        "--fast",
        action="store_true",
        help="Keep up to three strikes at each end of every expiry, including both sides. Skip full-fit accuracy checks.",
    )
    ap.add_argument(
        "--seed",
        type=int,
        default=41,
        help="Increase the starting seed by one for each surface.",
    )
    ap.add_argument(
        "--retries", type=int, default=3, help="Random restarts per surface."
    )
    ap.add_argument(
        "--max-evals",
        type=int,
        default=200,
        help="Maximum evaluations per restart.",
    )
    ap.add_argument(
        "--weight",
        choices=["iv", "vega", "bidask"],
        default="iv",
        help="Volatility fits require iv weights.",
    )
    ap.add_argument(
        "--feller-warn",
        action="store_true",
        help="Warn when Feller condition is violated.",
    )
    ap.add_argument(
        "--param-transform",
        choices=["none", "exp", "sigmoid"],
        default="none",
        help="Internal transform for optimizer stability.",
    )
    ap.add_argument(
        "--skip-manifest", action="store_true", help="Suppress manifest logging."
    )
    return ap.parse_args()


def _plot_params(df: pd.DataFrame, output_png: Path) -> None:
    if df.empty:
        raise ValueError("No calibration rows available for plotting.")

    df = df.sort_values("date").copy()
    df["iv_points"] = 100 * df["rmse_vol"]
    parameters = [
        ("kappa", r"Mean reversion $\kappa$ (per year)"),
        ("theta", r"Long-run variance $\theta$"),
        ("sigma_v", r"Volatility of variance $\sigma_v$"),
        ("rho", r"Correlation $\rho$"),
        ("v0", r"Initial variance $v_0$"),
    ]
    fit = (
        "prices implied by volatility"
        if df["metric"].iloc[0] == "price"
        else "implied volatilities"
    )
    mode = "Fast fit" if df["fast_mode"].iloc[0] else "Full fit"
    title = f"Heston parameters\n{mode} to {fit}"
    output_png.parent.mkdir(parents=True, exist_ok=True)

    # For a few dates, show the values and binding constraints directly.
    # Six independent vertical scales can magnify round-off into a trend.
    if len(df) <= 3:
        rows = parameters + [
            ("feller", r"Feller margin $2\kappa\theta - \sigma_v^2$"),
            ("rmse_price", "Price RMSE (price units)"),
            ("iv_points", "Volatility RMSE (percentage points)"),
        ]
        cells = [["Input date", *df["date"]]]
        for i, (key, label) in enumerate(rows):
            row = [label]
            for value in df[key]:
                text = f"{value:.5g}"
                if i < len(parameters):
                    if math.isclose(value, _LOWER[i], rel_tol=1e-8):
                        text += " (lower limit)"
                    if math.isclose(value, _UPPER[i], rel_tol=1e-8):
                        text += " (upper limit)"
                row.append(text)
            cells.append(row)

        fig, ax = plt.subplots(figsize=(4.1 + 2.2 * len(df), 4.4), layout="constrained")
        ax.set_axis_off()
        table = ax.table(
            cellText=cells, colWidths=[4.1] + [2.2] * len(df), bbox=[0, 0, 1, 1]
        )
        table.auto_set_font_size(False)
        table.set_fontsize(10)
        for (i, j), cell in table.get_celld().items():
            cell.visible_edges = "B"
            cell.set_edgecolor("#ced9d6")
            cell.PAD = 0.03
            cell.get_text().set_ha("right" if j else "left")
            if i == 0:
                cell.get_text().set(color="#135747", weight="bold")
    else:
        dates = pd.to_datetime(df["date"])
        fig, axes = plt.subplots(
            3, 2, figsize=(10, 8), sharex=True, layout="constrained"
        )
        panels = parameters + [("iv_points", "Volatility RMSE (percentage points)")]
        for ax, (key, label) in zip(axes.flat, panels):
            ax.plot(dates, df[key], "o", color="#13634d", markersize=5)
            ax.set_title(label, loc="left", fontsize=11)
            ax.grid(axis="y", alpha=0.25)
            ax.spines[["top", "right"]].set_visible(False)
        # Include the zero baseline and leave space for markers at both ends.
        errors = axes[-1, -1]
        maximum = df["iv_points"].max()
        if maximum > 0:
            errors.set_ylim(0, maximum * 1.1)
            errors.lines[0].set_clip_on(False)
        locator = mdates.AutoDateLocator(maxticks=5)
        axes[0, 0].xaxis.set_major_locator(locator)
        axes[0, 0].xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))

    fig.suptitle(title, fontsize=14)
    try:
        fig.savefig(output_png, dpi=180)
    finally:
        plt.close(fig)


def main() -> None:
    args = _parse_args()
    repo_inputs: List[Path] = resolve_inputs(args.inputs, args.pattern, args.input_dir)
    if len(repo_inputs) < 1:
        raise ValueError(
            "Need at least one normalized surface to build a parameter series."
        )

    rows = []
    output_dir = Path(args.output_csv).parent
    output_dir.mkdir(parents=True, exist_ok=True)
    per_run_dir = output_dir / "series_runs"
    per_run_dir.mkdir(parents=True, exist_ok=True)

    for idx, csv_path in enumerate(repo_inputs):
        df = pd.read_csv(csv_path)
        config = CalibrationConfig(
            fast=args.fast,
            metric=args.metric,
            seed=args.seed + idx,
            retries=args.retries,
            max_evals=args.max_evals,
            weight_mode=args.weight,
            feller_warn=args.feller_warn,
            param_transform=args.param_transform,
        )
        metrics, surface, diagnostics = calibrate_surface(df, config)
        for warning in diagnostics["warnings"]:
            print(warning)
        metrics["diagnostics"] = diagnostics
        metrics["input"] = str(csv_path)
        artifacts = save_calibration_outputs(surface, metrics, per_run_dir, args.fast)

        params = metrics["params"]
        trade_date = surface["date"].iloc[0].isoformat()
        rows.append(
            {
                "date": trade_date,
                "input_csv": str(csv_path),
                "fast_mode": bool(args.fast),
                "metric": args.metric,
                "weight_mode": config.weight_mode,
                "param_transform": config.param_transform,
                "kappa": params["kappa"],
                "theta": params["theta"],
                "sigma_v": params["sigma"],
                "rho": params["rho"],
                "v0": params["v0"],
                "rmse_vol": metrics["rmse_vol"],
                "rmspe_vol_pct": metrics["rmspe_vol_pct"],
                "rmse_price": metrics["rmse_price"],
                "n_obs": metrics["n_obs"],
                "feller": metrics["feller"],
                "n_strikes": metrics["n_strikes"],
                "n_maturities": metrics["n_maturities"],
                "params_json": str(artifacts["params_path"]),
                "figure_png": str(artifacts["figure_path"]),
                "table_csv": str(artifacts["table_path"]),
                "diagnostics": diagnostics,
            }
        )

    df = pd.DataFrame(rows).sort_values("date")
    output_csv = Path(args.output_csv)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False)

    output_png = Path(args.output_png)
    _plot_params(df, output_png)

    command = shlex.join([sys.executable] + sys.argv)
    manifest_entry = {
        "command": command,
        "fast": bool(args.fast),
        "metric": args.metric,
        "seed": args.seed,
        "retries": args.retries,
        "max_evals": args.max_evals,
        "weight_mode": args.weight,
        "param_transform": args.param_transform,
        "inputs": [str(p) for p in repo_inputs],
        "input_descriptors": describe_inputs(repo_inputs),
        "output_csv": str(output_csv),
        "output_png": str(output_png),
        "num_dates": int(len(df)),
        "dates": df["date"].tolist(),
        "rows": rows,
    }
    if not args.skip_manifest:
        update_run("heston_params_series", manifest_entry)

    print(f"Wrote parameter series CSV -> {output_csv}")
    print(f"Wrote parameter series PNG -> {output_png}")


if __name__ == "__main__":
    try:
        main()
    except (ArithmeticError, ValueError, RuntimeError, OSError) as exc:
        print(f"Heston series failed: {exc}", file=sys.stderr)
        sys.exit(2)
