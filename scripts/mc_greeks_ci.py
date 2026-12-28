#!/usr/bin/env python3
"""
Save Monte Carlo Greeks and their reported nominal 95% intervals as CSV and PNG.
"""
from __future__ import annotations

import argparse
import json
import math
import shlex
import subprocess
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from manifest_utils import ARTIFACTS_ROOT, describe_inputs, update_run
from protocol_utils import (
    load_protocol_configs,
    record_protocol_manifest,
    select_grid_block,
)


def _find_quant_cli(override: str | None) -> Path:
    if override:
        path = Path(override).expanduser()
        if path.is_file():
            return path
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


def _run_cli_json(cli: Path, args: List[str]) -> Dict[str, Any]:
    cmd = [str(cli), *[str(arg) for arg in args]]
    output = subprocess.check_output(cmd, text=True)
    return json.loads(output)


# Retain the existing CSV identifiers. quant_cli emits gamma_mixed under
# gamma_pathwise, so the chart names the estimator separately.
_GREEKS = {
    "delta": "Delta",
    "vega": "Vega",
    "gamma_lrm": "Gamma (LRM)",
    "gamma_pathwise": "Gamma (pathwise)",
    "theta": "Theta",
}


def _check_stat(stat: Any, label: str, field: str = "value") -> None:
    if not isinstance(stat, dict):
        raise ValueError(f"Missing statistic for {label}")
    for key in (field, "std_error", "ci_low", "ci_high"):
        value = stat.get(key)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"Invalid {label}.{key}")
    low, high, se = stat["ci_low"], stat["ci_high"], stat["std_error"]
    if se < 0 or not low <= stat[field] <= high or (se == 0 and low != high):
        raise ValueError(f"Invalid uncertainty for {label}")


def _records(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    _check_stat(result, "price", "price")
    greeks = result.get("greeks")
    if not isinstance(greeks, dict):
        raise ValueError("Missing Greeks payload")
    records = []
    for key, label in _GREEKS.items():
        stats = greeks.get(key)
        _check_stat(stats, key)
        records.append(
            {
                "greek": label,
                "estimate": stats["value"],
                "std_error": stats["std_error"],
                "ci_low": stats["ci_low"],
                "ci_high": stats["ci_high"],
            }
        )
    return records


def _plot_intervals(df: pd.DataFrame, paths: int, seed: int):
    # The CLI rounds each endpoint independently. Use the reported limits
    # directly, including asymmetric intervals and intervals rounded to a point.
    panels = (
        (["delta"], "Price change per unit of spot"),
        (["vega"], "Price change per unit of volatility (1.00)"),
        (["gamma_lrm", "gamma_pathwise"], "Delta change per unit of spot"),
        (["theta"], "Price change per year of elapsed time"),
    )
    fig, axes = plt.subplots(
        4,
        1,
        figsize=(8, 6.5),
        layout="constrained",
        gridspec_kw={"height_ratios": [1, 1, 1.6, 1]},
    )
    fig.suptitle(
        f"Monte Carlo Greeks  ·  {paths:,} antithetic pairs  ·  seed {seed}\n"
        "Nominal 95% intervals  ·  Rounded CLI bounds  ·  Separate scales",
        fontsize=13,
    )
    indexed = df.set_index("greek")
    for ax, (keys, unit) in zip(axes, panels):
        frame = indexed.loc[[_GREEKS[key] for key in keys]]
        labels = [
            "Gamma (mixed)" if key == "gamma_pathwise" else _GREEKS[key] for key in keys
        ]
        y = list(range(len(keys)))
        ax.hlines(y, frame["ci_low"], frame["ci_high"], color="#27725b", linewidth=2)
        ax.plot(frame["estimate"], y, "o", color="#163f35")
        ax.set_yticks(y, labels)
        ax.set_ylim(len(keys) - 0.5, -0.5)
        ax.set_xlabel(unit, fontsize=9)
        ax.grid(axis="x", color="#d8dfdc", linewidth=0.7)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)
        ax.spines[:].set_visible(False)
    return fig


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quant-cli", help="Path to quant_cli executable")
    ap.add_argument(
        "--fast", action="store_true", help="Halve the number of paths for CI pipelines"
    )
    ap.add_argument(
        "--scenario-grid", type=Path, help="Path to frozen scenario grid JSON"
    )
    ap.add_argument("--tolerances", type=Path, help="Path to frozen tolerance JSON")
    ap.add_argument(
        "--output",
        default=str(ARTIFACTS_ROOT / "mc_greeks_ci.png"),
        help="Figure output path",
    )
    ap.add_argument(
        "--csv",
        default=str(ARTIFACTS_ROOT / "mc_greeks_ci.csv"),
        help="CSV output path",
    )
    args = ap.parse_args()

    scenario_config, tolerance_config, provenance = load_protocol_configs(
        args.scenario_grid, args.tolerances
    )
    grid = select_grid_block(scenario_config, "mc_greeks_ci", args.fast)

    paths = int(grid["paths"])
    steps = int(grid["steps"])
    seed = int(grid["seed"])
    cli = _find_quant_cli(args.quant_cli)

    market = {
        "spot": float(grid["spot"]),
        "strike": float(grid["strike"]),
        "rate": float(grid["rate"]),
        "dividend": float(grid["dividend"]),
        "vol": float(grid["vol"]),
        "tenor": float(grid["tenor"]),
    }

    cmd = [
        "mc",
        market["spot"],
        market["strike"],
        market["rate"],
        market["dividend"],
        market["vol"],
        market["tenor"],
        paths,
        seed,
        1,
        "none",
        "none",
        steps,
        "--greeks",
        "--ci",
        "--rng=counter",
        "--json",
    ]
    result = _run_cli_json(cli, cmd)
    try:
        records = _records(result)
        expected = {
            "paths": paths,
            "seed": seed,
            "steps": steps,
            "rng": "counter",
            "antithetic": 1,
        }
        if paths < 2 or any(
            result.get(key) != value for key, value in expected.items()
        ):
            raise ValueError(
                "CLI run metadata does not match the requested antithetic run"
            )
    except (ValueError, OverflowError) as exc:
        raise SystemExit(f"Invalid quant_cli result: {exc}") from exc

    df = pd.DataFrame(records)
    csv_path = Path(args.csv)
    fig_path = Path(args.output)
    if csv_path.resolve() == fig_path.resolve():
        raise SystemExit("Choose distinct CSV and figure paths")

    tol = tolerance_config.get("mc_greeks_ci", {})
    max_std_error = float(df["std_error"].max())
    std_error_ok = None
    if "max_std_error" in tol:
        std_error_ok = max_std_error <= float(tol["max_std_error"])

    fig = _plot_intervals(df, paths, seed)
    try:
        fig_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(fig_path, dpi=180)
    finally:
        plt.close(fig)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    # Preserve the CLI's reported values, including sub-1e-8 bounds.
    df.to_csv(csv_path, index=False)

    protocol_entry = record_protocol_manifest(
        scenario_config, tolerance_config, provenance
    )
    payload = {
        "command": shlex.join([str(cli), *[str(arg) for arg in cmd]]),
        "paths": paths,
        "seed": seed,
        "steps": steps,
        "rng": "counter",
        "antithetic": True,
        "csv": str(csv_path),
        "figure": str(fig_path),
        "records": records,
        "price": float(result["price"]),
        "std_error": float(result["std_error"]),
        "max_std_error": max_std_error,
        "protocol": protocol_entry,
        "tolerances": tol,
        "tolerance_checks": {"max_std_error_ok": std_error_ok},
        "inputs": describe_inputs([cli, args.scenario_grid, args.tolerances]),
    }
    update_run("mc_greeks_ci", payload)

    print(f"Wrote {csv_path}")
    print(f"Wrote {fig_path}")


if __name__ == "__main__":
    main()
