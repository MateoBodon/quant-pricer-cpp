#!/usr/bin/env python3
"""Measure pricing error and elapsed time at each fixed path count.

The original CSV keeps its column names for old readers. Its rmse_* fields
project standard deviations by assuming inverse square root scaling for both
methods. The chart and companion measurements CSV use the actual runs.
European errors use Black–Scholes. Arithmetic Asian errors use a separate
calculation of lower and upper prices for the same 12 fixings.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shlex
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import asian_bounds
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from manifest_utils import ARTIFACTS_ROOT, MANIFEST_PATH, update_run
from matplotlib.ticker import FuncFormatter
from report_files import stage_report
from scipy.stats import norm, qmc


@dataclass
class MarketSpec:
    spot: float = 100.0
    strike: float = 100.0
    rate: float = 0.02
    dividend: float = 0.00
    vol: float = 0.2
    tenor: float = 1.0


def black_scholes_call(mkt: MarketSpec) -> float:
    S, K, r, q, sigma, T = (
        mkt.spot,
        mkt.strike,
        mkt.rate,
        mkt.dividend,
        mkt.vol,
        mkt.tenor,
    )
    if T <= 0:
        return max(S - K, 0.0)
    sqrtT = math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / (sigma * sqrtT)
    d2 = d1 - sigma * sqrtT
    nd1 = 0.5 * (1.0 + math.erf(d1 / math.sqrt(2.0)))
    nd2 = 0.5 * (1.0 + math.erf(d2 / math.sqrt(2.0)))
    return S * math.exp(-q * T) * nd1 - K * math.exp(-r * T) * nd2


def simulate_call_price(mkt: MarketSpec, normals: np.ndarray) -> float:
    z = normals.reshape(-1)
    drift = (mkt.rate - mkt.dividend - 0.5 * mkt.vol**2) * mkt.tenor
    diffusion = mkt.vol * math.sqrt(mkt.tenor) * z
    terminal = mkt.spot * np.exp(drift + diffusion)
    payoff = np.maximum(terminal - mkt.strike, 0.0)
    return math.exp(-mkt.rate * mkt.tenor) * float(np.mean(payoff))


def simulate_asian_price(mkt: MarketSpec, normals: np.ndarray, steps: int) -> float:
    normals = normals.reshape(-1, steps)
    dt = mkt.tenor / steps
    drift = (mkt.rate - mkt.dividend - 0.5 * mkt.vol**2) * dt
    diffusion = mkt.vol * math.sqrt(dt) * normals
    log_paths = np.cumsum(drift + diffusion, axis=1)
    spot_paths = mkt.spot * np.exp(log_paths)
    averages = np.mean(spot_paths, axis=1)
    payoff = np.maximum(averages - mkt.strike, 0.0)
    return math.exp(-mkt.rate * mkt.tenor) * float(np.mean(payoff))


def generate_normals(paths: int, dims: int, method: str, seed: int) -> np.ndarray:
    if method == "prng":
        rng = np.random.default_rng(seed)
        return rng.standard_normal(size=(paths, dims))
    sobol = qmc.Sobol(d=dims, scramble=True, seed=seed)
    u = sobol.random(paths)
    u = np.clip(u, 1e-12, 1.0 - 1e-12)
    return norm.ppf(u)


def estimator(
    mkt: MarketSpec,
    paths: int,
    method: str,
    seed: int,
    kind: str,
    steps: int,
) -> float:
    dims = 1 if kind == "call" else steps
    normals = generate_normals(paths, dims, method, seed)
    if kind == "call":
        return simulate_call_price(mkt, normals)
    return simulate_asian_price(mkt, normals, steps)


def dispersion_over_replicates(
    mkt: MarketSpec,
    paths: int,
    method: str,
    kind: str,
    steps: int,
    reps: int,
    base_seed: int,
) -> Tuple[float, float, float]:
    estimates: List[float] = []
    tic = perf_counter()
    for rep in range(reps):
        seed = base_seed + rep * 991
        estimates.append(
            estimator(
                mkt=mkt,
                paths=paths,
                method=method,
                seed=seed,
                kind=kind,
                steps=steps,
            )
        )
    duration = perf_counter() - tic
    estimates_arr = np.array(estimates, dtype=float)
    spread = float(np.std(estimates_arr, ddof=1))
    mean_est = float(np.mean(estimates_arr))
    return spread, mean_est, duration


def pricing_error(mean: float, sd: float, reference: float, reps: int) -> float:
    """RMS error of the individual runs, with sd computed using divisor reps−1."""
    if not math.isfinite(mean - reference):
        raise ValueError("Expected a finite difference from the reference")
    return asian_bounds.rmse_range(mean, sd, reps, reference, reference)[0]


def asian_reference(mkt: MarketSpec, steps: int) -> dict:
    """Match every input before attaching the independent calculation."""
    expected = MarketSpec(
        asian_bounds.SPOT,
        asian_bounds.STRIKE,
        asian_bounds.RATE,
        asian_bounds.DIVIDEND,
        asian_bounds.VOL,
        asian_bounds.TENOR,
    )
    if mkt != expected or steps != 12:
        raise ValueError("The reference requires the published 12-fixing contract")
    settings = dict(
        version=1, market=vars(mkt), fixings=steps, include_spot=False, resolution=1024
    )
    raw = json.dumps(settings, sort_keys=True, allow_nan=False).encode()
    low, high = asian_bounds.bounds(steps, settings["resolution"])
    return dict(
        settings=settings, sha256=hashlib.sha256(raw).hexdigest(), low=low, high=high
    )


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fast", action="store_true", help="Use fewer paths for CI")
    ap.add_argument(
        "--output",
        default=str(ARTIFACTS_ROOT / "qmc_vs_prng_equal_time.png"),
        help="Output figure path",
    )
    ap.add_argument(
        "--csv",
        default=str(ARTIFACTS_ROOT / "qmc_vs_prng_equal_time.csv"),
        help="CSV output path for summary table",
    )
    ap.add_argument("--seed", type=int, default=4242)
    ap.add_argument(
        "--budget-count",
        type=int,
        default=6,
        help="Number of projected time budgets per payoff in the historical table",
    )
    args = ap.parse_args(argv)
    csv_path = Path(args.csv)
    fig_path = Path(args.output)
    if csv_path.suffix.lower() != ".csv" or not fig_path.suffix:
        ap.error("Choose a .csv table and a figure with a file extension")
    measured_path = csv_path.with_name(csv_path.stem + "_measurements.csv")
    try:
        with stage_report(
            [Path(__file__), Path(asian_bounds.__file__)],
            [csv_path, measured_path, fig_path],
            write_manifest=True,
        ) as (staged, sources):
            _run(args, csv_path, measured_path, fig_path, staged, sources)
    except (ArithmeticError, ValueError, OSError, RuntimeError) as exc:
        ap.error(str(exc))
    print(f"Wrote {fig_path}")
    print(f"Wrote measurements to {measured_path}")
    print(f"Wrote the historical square-root projection to {csv_path}")


def _run(args, csv_path, measured_path, fig_path, staged, sources) -> None:

    mkt_call = MarketSpec()
    mkt_asian = MarketSpec()
    steps_asian = 12

    if args.fast:
        path_grid = [256, 512, 1024, 2048]
        reps = 6
    else:
        path_grid = [512, 1024, 2048, 4096, 8192, 16384]
        reps = 12

    budget_count = max(3, args.budget_count)

    summary_rows: List[Dict[str, float | str]] = []
    measurements: List[Dict[str, float | str | None]] = []
    payload_stats: Dict[str, Dict[str, Dict[str, float | List[float]]]] = {}

    payoff_specs = [
        ("call", mkt_call, 1, "European call"),
        ("asian", mkt_asian, steps_asian, "Asian call, 12 fixings"),
    ]

    for kind, mkt, steps, _title in payoff_specs:
        reference = black_scholes_call(mkt) if kind == "call" else None
        payload_stats[kind] = {}
        method_stats: Dict[str, Dict[str, float | List[float]]] = {}
        for method in ["prng", "qmc"]:
            stats: List[Dict[str, float]] = []
            for idx, paths in enumerate(path_grid):
                spread, mean_est, duration = dispersion_over_replicates(
                    mkt=mkt,
                    paths=paths,
                    method=method,
                    kind=kind,
                    steps=steps,
                    reps=reps,
                    base_seed=args.seed + idx * 199,
                )
                if not (
                    math.isfinite(mean_est)
                    and 0 < spread < math.inf
                    and 0 < duration < math.inf
                ):
                    raise ValueError(
                        f"Invalid timing or sample dispersion for {kind}, {method}, {paths} paths"
                    )
                measurements.append(
                    {
                        "payoff": kind,
                        "method": method,
                        "paths": paths,
                        "replicates": reps,
                        "mean_price": mean_est,
                        "sd_price": spread,
                        "seconds_per_run": duration / reps,
                        "reference_price": reference,
                        "price_rmse": (
                            pricing_error(mean_est, spread, reference, reps)
                            if reference is not None
                            else None
                        ),
                    }
                )
                stats.append(
                    {
                        "paths": paths,
                        "deviation": spread,
                        "mean": mean_est,
                        "duration": duration,
                    }
                )
            log_paths = np.log([s["paths"] for s in stats])
            log_rmse = np.log([s["deviation"] for s in stats])
            slope, intercept = np.polyfit(log_paths, log_rmse, 1)
            time_per_run = np.array([s["duration"] / reps for s in stats], dtype=float)
            time_per_path = time_per_run / np.array(
                [s["paths"] for s in stats], dtype=float
            )
            rmse_constant = float(
                np.mean([s["deviation"] * math.sqrt(s["paths"]) for s in stats])
            )
            avg_time_per_path = float(np.mean(time_per_path))
            stats_dict = {
                "paths": [s["paths"] for s in stats],
                "deviation": [s["deviation"] for s in stats],
                "means": [s["mean"] for s in stats],
                "duration_per_run": time_per_run.tolist(),
                "avg_time_per_path": avg_time_per_path,
                "rmse_constant": rmse_constant,
                "slope": float(slope),
                "intercept": float(intercept),
            }
            method_stats[method] = stats_dict
            payload_stats[kind][method] = stats_dict

        min_budget = min(
            min(method_stats[method]["duration_per_run"])  # type: ignore[arg-type]
            for method in ["prng", "qmc"]
        )
        max_budget = max(
            max(method_stats[method]["duration_per_run"])  # type: ignore[arg-type]
            for method in ["prng", "qmc"]
        )
        time_grid = np.geomspace(min_budget, max_budget, num=budget_count)
        payload_stats[kind]["time_grid"] = list(map(float, time_grid))

        for method in ["prng", "qmc"]:
            avg_time = float(method_stats[method]["avg_time_per_path"])  # type: ignore[assignment]
            rmse_const = float(method_stats[method]["rmse_constant"])  # type: ignore[assignment]
            rmse_vs_time: List[float] = []
            paths_vs_time: List[float] = []
            for budget in time_grid:
                effective_paths = max(1.0, budget / avg_time)
                paths_vs_time.append(effective_paths)
                rmse_vs_time.append(rmse_const / math.sqrt(effective_paths))
            method_stats[method]["rmse_vs_time"] = rmse_vs_time  # type: ignore[index]
            method_stats[method]["paths_vs_time"] = paths_vs_time  # type: ignore[index]

        for idx, budget in enumerate(time_grid):
            rmse_prng = method_stats["prng"]["rmse_vs_time"][idx]  # type: ignore[index]
            rmse_qmc = method_stats["qmc"]["rmse_vs_time"][idx]  # type: ignore[index]
            summary_rows.append(
                {
                    "payoff": kind,
                    "time_seconds": float(budget),
                    "statistic": "projected_standard_deviation",
                    "paths_prng": float(method_stats["prng"]["paths_vs_time"][idx]),  # type: ignore[index]
                    "paths_qmc": float(method_stats["qmc"]["paths_vs_time"][idx]),  # type: ignore[index]
                    "rmse_prng": float(rmse_prng),
                    "rmse_qmc": float(rmse_qmc),
                    "rmse_ratio": float(rmse_prng / rmse_qmc),
                }
            )

    # The deterministic comparison belongs outside every timing interval.
    asian = asian_reference(mkt_asian, steps_asian)
    for row in measurements:
        low = high = row["reference_price"]
        if row["payoff"] == "asian":
            low, high = asian["low"], asian["high"]
        rmse_low, rmse_high = asian_bounds.rmse_range(
            row["mean_price"], row["sd_price"], row["replicates"], low, high
        )
        row.update(
            reference_low=low,
            reference_high=high,
            price_rmse_low=rmse_low,
            price_rmse_high=rmse_high,
        )

    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(staged[csv_path], index=False, float_format="%.10f")
    measured = pd.DataFrame(measurements)
    measured.to_csv(staged[measured_path], index=False)
    fig, axes = plt.subplots(2, 2, figsize=(9.35, 6.8), sharex=True, sharey="row")
    fig.subplots_adjust(
        top=0.795, bottom=0.15, left=0.116, right=0.973, wspace=0.13, hspace=0.15
    )
    fig.text(
        0.028,
        0.939,
        "Pricing error and runtime",
        fontsize=16,
        weight="bold",
        color="#162e43",
    )
    fig.text(
        0.028,
        0.89,
        f"Each point covers {reps} runs. The Asian call uses the upper bound on pricing error.",
        fontsize=10,
    )
    for col, (kind, _, __, title) in enumerate(payoff_specs):
        for method, marker, color, label in [
            ("prng", "o-", "#1462a5", "Pseudorandom"),
            ("qmc", "s--", "#007163", "Scrambled Sobol"),
        ]:
            block = measured.loc[
                (measured.payoff == kind) & (measured.method == method)
            ]
            for ax, values in zip(
                axes[:, col], (block.price_rmse_high, 1000 * block.seconds_per_run)
            ):
                ax.plot(
                    block.paths, values, marker, color=color, label=label, lw=1.8, ms=5
                )
                ax.set_xscale("log", base=2)
                ax.set_yscale("log")
                ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"{y:g}"))
                ax.set_xticks(path_grid, [f"{n:,}" for n in path_grid])
                ax.minorticks_off()
                ax.grid(axis="y", color="#dae2e8")
                ax.spines[["top", "right"]].set_visible(False)
                ax.tick_params(labelsize=9)
        axes[0, col].set_title(title, loc="left", pad=8, color="#162e43", weight="bold")
        axes[1, col].set_xlabel("Paths per run")
    axes[0, 0].set_ylabel("RMSE (price units)")
    axes[1, 0].set_ylabel("Mean time per run (ms)")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=2, frameon=False)
    try:
        fig.savefig(staged[fig_path], dpi=180)
    finally:
        plt.close(fig)

    time_per_path_payload: Dict[str, Dict[str, float]] = {}
    slopes_payload: Dict[str, Dict[str, float]] = {}
    rmse_const_payload: Dict[str, Dict[str, float]] = {}
    time_grid_payload: Dict[str, List[float]] = {}
    for kind, methods in payload_stats.items():
        time_grid_payload[kind] = list(methods.get("time_grid", []))  # type: ignore[arg-type]
        time_per_path_payload[kind] = {}
        slopes_payload[kind] = {}
        rmse_const_payload[kind] = {}
        for method_name, stats in methods.items():
            if method_name == "time_grid":
                continue
            time_per_path_payload[kind][method_name] = float(stats["avg_time_per_path"])
            slopes_payload[kind][method_name] = float(stats["slope"])
            rmse_const_payload[kind][method_name] = float(stats["rmse_constant"])

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "fast": bool(args.fast),
        "seed": args.seed,
        "paths": path_grid,
        "reps": reps,
        "budget_count": budget_count,
        "csv": str(csv_path),
        "figure": str(fig_path),
        "csv_rows": int(len(summary_df)),
        "time_per_path": time_per_path_payload,
        "slopes": slopes_payload,
        "time_grid": time_grid_payload,
        "rmse_constants": rmse_const_payload,
        "summary_rows": summary_rows,
        "command": shlex.join([sys.executable] + sys.argv),
        "measurements": str(measured_path),
        "figure_statistic": "run_price_rmse_upper",
        "asian_reference": asian,
        "csv_statistic": "projected_standard_deviation",
        "european_reference": black_scholes_call(mkt_call),
        "inputs": sources,
    }
    update_run("qmc_vs_prng_equal_time", payload, staged_path=staged[MANIFEST_PATH])


if __name__ == "__main__":
    main()
