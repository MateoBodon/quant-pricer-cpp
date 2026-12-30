#!/usr/bin/env python3
"""Fit one Heston surface per date and save the estimates in one table.

Supply one normalized CSV per valuation date. All files must refer to the
same underlying for a meaningful comparison. The schema contains no ticker,
so check this before fitting. This command defaults to price loss.

For example, with a local directory named surfaces,
    python scripts/calibrate_heston_series.py --input-dir surfaces --pattern '*.csv' \
        --artifacts-dir results --output results/series.csv --skip-manifest

Use a fresh output directory. A later fit can fail after earlier dates
have written their individual results. Check for a successful exit before
using the combined series.
"""
from __future__ import annotations

import argparse
import glob
import json
import shlex
import sys
from pathlib import Path
from typing import Iterable, List

import pandas as pd
from calibrate_heston import (
    CalibrationConfig,
    calibrate_surface,
    save_calibration_outputs,
    trade_date,
)
from manifest_utils import ARTIFACTS_ROOT, describe_inputs, update_run


def resolve_inputs(inputs: Iterable[str], pattern: str, input_dir: str) -> List[Path]:
    paths: List[Path] = []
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
    return paths


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Fit Heston to one option surface per date."
    )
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
    ap.add_argument(
        "--output",
        default=str(ARTIFACTS_ROOT / "heston" / "series_params.csv"),
        help="CSV collecting calibration parameters",
    )
    ap.add_argument(
        "--artifacts-dir",
        default=str(ARTIFACTS_ROOT / "heston"),
        help="Directory for per-date artifacts",
    )
    ap.add_argument("--metric", choices=["price", "vol"], default="price")
    ap.add_argument(
        "--fast",
        action="store_true",
        help="Keep up to three strikes at each end of every expiry, including both sides. Skip full-fit accuracy checks.",
    )
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--retries", type=int, default=4)
    ap.add_argument("--max-evals", type=int, default=200)
    ap.add_argument(
        "--weight",
        choices=["iv", "vega", "bidask"],
        default="iv",
        help="Volatility fits require iv weights.",
    )
    ap.add_argument("--feller-warn", action="store_true")
    ap.add_argument(
        "--param-transform",
        choices=["none", "exp", "sigmoid"],
        default="none",
    )
    ap.add_argument(
        "--skip-manifest", action="store_true", help="Suppress manifest updates"
    )
    args = ap.parse_args()

    inputs = resolve_inputs(args.inputs, args.pattern, args.input_dir)
    output_dir = Path(args.artifacts_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    diagonals = []
    for idx, path in enumerate(inputs):
        print(f"[{idx+1}/{len(inputs)}] Calibrating {path}")
        df = pd.read_csv(path)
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
        metrics["input"] = str(path)
        outputs = save_calibration_outputs(surface, metrics, output_dir, args.fast)
        params = metrics["params"]
        diag_entries = {
            "date": surface["date"].iloc[0].isoformat(),
            **diagnostics,
        }
        diagonals.append(diag_entries)
        row_diag = json.dumps(diagnostics)
        rows.append(
            {
                "date": surface["date"].iloc[0].isoformat(),
                "input_csv": str(path),
                "fast_mode": bool(args.fast),
                "metric": args.metric,
                "weight_mode": config.weight_mode,
                "param_transform": config.param_transform,
                "kappa": params["kappa"],
                "theta": params["theta"],
                "sigma": params["sigma"],
                "rho": params["rho"],
                "v0": params["v0"],
                "rmse_price": metrics["rmse_price"],
                "rmse_vol": metrics["rmse_vol"],
                "rmspe_price_pct": metrics["rmspe_price_pct"],
                "rmspe_vol_pct": metrics["rmspe_vol_pct"],
                "feller": metrics["feller"],
                "n_obs": metrics["n_obs"],
                "cost": metrics["cost"],
                "nit": metrics["nit"],
                "params_json": str(outputs["params_path"]),
                "figure_png": str(outputs["figure_path"]),
                "table_csv": str(outputs["table_path"]),
                "diagnostics": row_diag,
            }
        )

    df = pd.DataFrame(rows).sort_values("date")
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    print(f"Wrote series parameters -> {out_path}")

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
        "inputs": [str(p) for p in inputs],
        "input_descriptors": describe_inputs(inputs),
        "artifacts_dir": str(output_dir),
        "series_csv": str(out_path),
        "num_dates": int(len(rows)),
        "dates": df["date"].tolist(),
        "entries": rows,
        "diagnostics": diagonals,
    }
    if not args.skip_manifest:
        update_run("heston_series", manifest_entry)


if __name__ == "__main__":
    try:
        main()
    except (ArithmeticError, ValueError, RuntimeError, OSError) as exc:
        print(f"Heston series failed: {exc}", file=sys.stderr)
        sys.exit(2)
