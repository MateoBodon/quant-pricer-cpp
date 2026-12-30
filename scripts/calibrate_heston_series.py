#!/usr/bin/env python3
"""Fit one Heston surface per date and save the estimates in one table.

Supply one normalized CSV per valuation date. All files must refer to the
same underlying for a meaningful comparison. The schema contains no ticker,
so check this before fitting. This command defaults to price loss.

For example, with a local directory named surfaces,
    python scripts/calibrate_heston_series.py --input-dir surfaces --pattern '*.csv' \
        --artifacts-dir results --output results/series.csv --skip-manifest

Dates are fitted in chronological order with the same starting points.
A failed fit or render leaves an existing report in place. Use a separate
directory for each comparison and wait for the command to finish.
"""
from __future__ import annotations

import argparse
import glob
import json
import shlex
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Callable, Iterable

import pandas as pd
from calibrate_heston import (
    add_fit_options,
    calibrate_surface,
    fit_options,
    save_calibration_outputs,
    trade_date,
)
from heston_files import dated_files, stage_report
from manifest_utils import ARTIFACTS_ROOT, MANIFEST_PATH, update_run


def _by_date(inputs: Iterable[str], pattern: str, input_dir: str) -> dict[date, Path]:
    paths: list[Path] = []
    for item in inputs:
        paths.append(Path(item))
    if not paths:
        search_pattern = pattern
        if not Path(pattern).anchor:
            search_pattern = str(Path(input_dir) / pattern)
        paths = [Path(p) for p in sorted(glob.glob(search_pattern))]
    if not paths:
        raise FileNotFoundError(f"No input CSV files matched pattern '{pattern}'")
    # Both series commands name per-surface files by date. Check all dates
    # before the first fit so one input cannot overwrite another.
    seen = {}
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(f"Missing input surface: {path}")
        date = trade_date(pd.read_csv(path, usecols=["date"])["date"])
        if date in seen:
            raise ValueError(f"Duplicate trade date {date} in {seen[date]} and {path}")
        seen[date] = path
    return dict(sorted(seen.items()))


def resolve_inputs(inputs: Iterable[str], pattern: str, input_dir: str) -> list[Path]:
    """List the unique input surfaces from earliest to latest."""
    return list(_by_date(inputs, pattern, input_dir).values())


def add_series_options(ap: argparse.ArgumentParser) -> None:
    ap.add_argument(
        "--inputs",
        nargs="*",
        default=[],
        help="Explicit list of normalized CSV files",
    )
    ap.add_argument(
        "--pattern",
        default="spx_*.csv",
        help="Glob pattern (relative to --input-dir) when --inputs is empty",
    )
    ap.add_argument(
        "--input-dir",
        default="data/normalized",
        help="Directory to search when using --pattern",
    )
    add_fit_options(ap)


def fit_series(
    args: argparse.Namespace,
    *,
    plot: Callable[[pd.DataFrame, Path], None] | None = None,
) -> None:
    """Use one fitting path for both commands, including the restart sequence."""
    ordered = _by_date(args.inputs, args.pattern, args.input_dir)
    inputs = list(ordered.values())
    config = fit_options(args)
    if plot is None:
        output = Path(args.output)
        directory = Path(args.artifacts_dir)
        figure = None
    else:
        output = Path(args.output_csv)
        directory = output.parent / "series_runs"
        figure = Path(args.output_png)
        if figure.suffix.lower() != ".png":
            raise ValueError("Choose a figure name ending in .png")

    targets = [f for day in ordered for f in dated_files(directory, day)]
    targets.append(output)
    if figure is not None:
        targets.append(figure)
    with stage_report(inputs, targets, write_manifest=not args.skip_manifest) as (
        staged,
        sources,
    ):
        rows = []
        diagnostics = []
        for index, (day, path) in enumerate(ordered.items(), 1):
            print(f"[{index}/{len(ordered)}] Calibrating {path}")
            df = pd.read_csv(path)
            if trade_date(df["date"]) != day:
                raise ValueError(f"Input date changed before calibration: {path}")
            # calibrate_surface starts a fresh generator from config.seed.
            # A date's fit must not depend on which other files were supplied.
            metrics, surface, diag = calibrate_surface(df, config)
            for warning in diag["warnings"]:
                print(warning)
            metrics.update(diagnostics=diag, input=str(path), settings=asdict(config))
            files = save_calibration_outputs(
                surface, metrics, directory, config.fast, staged=staged
            )
            diagnostics.append({"date": day.isoformat(), **diag})
            params = metrics["params"]
            # Keep the established parameter spelling for each command.
            row = {
                "date": day.isoformat(),
                "input_csv": str(path),
                "fast_mode": config.fast,
                "metric": config.metric,
                "weight_mode": config.weight_mode,
                "param_transform": config.param_transform,
                "kappa": params["kappa"],
                "theta": params["theta"],
                "sigma_v" if plot is not None else "sigma": params["sigma"],
                "rho": params["rho"],
                "v0": params["v0"],
                "rmse_price": metrics["rmse_price"],
                "rmse_vol": metrics["rmse_vol"],
                "rmspe_price_pct": metrics["rmspe_price_pct"],
                "rmspe_vol_pct": metrics["rmspe_vol_pct"],
                "feller": metrics["feller"],
                "n_obs": metrics["n_obs"],
                "n_strikes": metrics["n_strikes"],
                "n_maturities": metrics["n_maturities"],
                "cost": metrics["cost"],
                "nit": metrics["nit"],
                "params_json": str(files["params_path"]),
                "figure_png": str(files["figure_path"]),
                "table_csv": str(files["table_path"]),
                "diagnostics": diag if plot is not None else json.dumps(diag),
                "seed": config.seed,
                "retries": config.retries,
                "max_evals": config.max_evals,
            }
            rows.append(row)

        frame = pd.DataFrame(rows)
        if plot is not None and figure is not None:
            plot(frame, staged[figure])
            frame["diagnostics"] = frame["diagnostics"].map(json.dumps)
        frame.to_csv(staged[output], index=False)

        if not args.skip_manifest:
            entry = {
                "command": shlex.join([sys.executable] + sys.argv),
                **asdict(config),
                "inputs": [str(p) for p in inputs],
                "input_descriptors": sources,
                "num_dates": len(rows),
                "dates": frame["date"].tolist(),
            }
            if figure is None:
                key = "heston_series"
                entry.update(
                    artifacts_dir=str(directory),
                    series_csv=str(output),
                    entries=rows,
                    diagnostics=diagnostics,
                )
            else:
                key = "heston_params_series"
                entry.update(output_csv=str(output), output_png=str(figure), rows=rows)
            update_run(key, entry, staged_path=staged[MANIFEST_PATH])

    print(f"Wrote series parameters -> {output}")
    if figure is not None:
        print(f"Wrote parameter series PNG -> {figure}")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Fit Heston to one option surface per date."
    )
    add_series_options(ap)
    ap.add_argument(
        "--output",
        default=str(ARTIFACTS_ROOT / "heston" / "series_params.csv"),
        help="CSV collecting calibration parameters",
    )
    ap.add_argument(
        "--artifacts-dir",
        default=str(ARTIFACTS_ROOT / "heston" / "table_runs"),
        help="Directory for per-date artifacts",
    )
    fit_series(ap.parse_args())


if __name__ == "__main__":
    try:
        main()
    except (ArithmeticError, ValueError, RuntimeError, OSError) as exc:
        print(f"Heston series failed: {exc}", file=sys.stderr)
        sys.exit(2)
