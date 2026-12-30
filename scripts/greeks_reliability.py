#!/usr/bin/env python3
"""Compare Monte Carlo delta and gamma with the Black–Scholes call.

At each path count, all methods share the same normal draws. Each new
count uses the next batch of draws from the seeded generator. The CSV
gives the mean and its standard error, plus the variance of individual
path contributions. The figure compares precision across sample sizes
and the estimates against their analytic values at the largest count.
"""

from __future__ import annotations

import argparse
import math
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from manifest_utils import ARTIFACTS_ROOT, MANIFEST_PATH, update_run
from matplotlib.ticker import MaxNLocator, NullLocator
from report_files import stage_report


@dataclass(frozen=True)
class McSpec:
    spot: float = 100.0
    strike: float = 100.0
    rate: float = 0.015
    dividend: float = 0.0
    vol: float = 0.20
    time: float = 0.5
    bump: float = 0.01


def _delta_pathwise(
    st: np.ndarray, payoff_mask: np.ndarray, spec: McSpec, discount: float
) -> np.ndarray:
    return discount * payoff_mask * (st / spec.spot)


def _delta_lr(
    payoff: np.ndarray, z: np.ndarray, spec: McSpec, discount: float
) -> np.ndarray:
    return discount * payoff * (z / (spec.spot * spec.vol * math.sqrt(spec.time)))


def _delta_fd(
    payoff_up: np.ndarray, payoff_dn: np.ndarray, spec: McSpec, discount: float
) -> np.ndarray:
    return discount * (payoff_up - payoff_dn) / (2.0 * spec.spot * spec.bump)


def _gamma_lr(
    payoff: np.ndarray, z: np.ndarray, spec: McSpec, discount: float
) -> np.ndarray:
    # Holding the terminal price fixed, the second density derivative
    # includes the derivative of the 1/spot factor in the delta weight.
    # Dropping that term adds delta / spot to the expected gamma.
    vol_time = spec.vol * math.sqrt(spec.time)
    weight = (z * z - 1.0 - vol_time * z) / (spec.spot * vol_time) ** 2
    return discount * payoff * weight


def _gamma_fd(
    payoff_up: np.ndarray,
    payoff: np.ndarray,
    payoff_dn: np.ndarray,
    spec: McSpec,
    discount: float,
) -> np.ndarray:
    denom = (spec.spot * spec.bump) ** 2
    return discount * (payoff_up - 2.0 * payoff + payoff_dn) / denom


def _simulate(
    n_paths: int,
    rng: np.random.Generator,
    spec: McSpec,
) -> dict[str, np.ndarray]:
    z = rng.standard_normal(n_paths)
    drift = (spec.rate - spec.dividend - 0.5 * spec.vol * spec.vol) * spec.time
    diffusion = spec.vol * math.sqrt(spec.time) * z
    s_terminal = spec.spot * np.exp(drift + diffusion)

    spot_up = spec.spot * (1.0 + spec.bump)
    spot_dn = spec.spot * (1.0 - spec.bump)
    st_up = spot_up * np.exp(drift + diffusion)
    st_dn = spot_dn * np.exp(drift + diffusion)

    payoff = np.maximum(s_terminal - spec.strike, 0.0)
    payoff_up = np.maximum(st_up - spec.strike, 0.0)
    payoff_dn = np.maximum(st_dn - spec.strike, 0.0)
    discount = math.exp(-spec.rate * spec.time)
    itm_mask = (s_terminal > spec.strike).astype(float)

    samples = {
        "delta_pathwise": _delta_pathwise(s_terminal, itm_mask, spec, discount),
        "delta_lr": _delta_lr(payoff, z, spec, discount),
        "delta_fd": _delta_fd(payoff_up, payoff_dn, spec, discount),
        "gamma_lr": _gamma_lr(payoff, z, spec, discount),
        "gamma_fd": _gamma_fd(payoff_up, payoff, payoff_dn, spec, discount),
    }
    return samples


def _summaries(n_paths: int, samples: dict[str, np.ndarray]) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = []
    for key, values in samples.items():
        greek = "delta" if key.startswith("delta") else "gamma"
        mean = float(np.mean(values))
        std = float(np.std(values, ddof=1))
        stderr = std / math.sqrt(n_paths)
        rows.append(
            {
                "N": int(n_paths),
                "method": key,
                "greek": greek,
                "estimate": mean,
                "std_error": stderr,
                "variance": std * std,
            }
        )
    return rows


def _analytic(spec: McSpec) -> dict[str, float]:
    """Spot derivatives of the Black–Scholes call with continuous dividends."""
    vol_time = spec.vol * math.sqrt(spec.time)
    carry = (spec.rate - spec.dividend) * spec.time
    d1 = (math.log(spec.spot / spec.strike) + carry) / vol_time + 0.5 * vol_time
    discount = math.exp(-spec.dividend * spec.time)
    return {
        "delta": discount * 0.5 * math.erfc(-d1 / math.sqrt(2.0)),
        "gamma": discount
        * math.exp(-0.5 * d1**2)
        / (math.sqrt(2.0 * math.pi) * spec.spot * vol_time),
    }


def _figure(df: pd.DataFrame, spec: McSpec):
    if df.empty:
        raise ValueError("No data to plot for Greeks reliability.")
    methods = {
        "fd": ("Central difference", "#24669a", "s"),
        "pathwise": ("Pathwise", "#087760", "o"),
        "lr": ("Likelihood ratio", "#ac4e1d", "D"),
    }
    ink, muted, grid = "#18353b", "#435f65", "#d6e0e0"
    counts = sorted(df["N"].unique())
    n = counts[-1]
    refs = _analytic(spec)
    fig, axes = plt.subplots(2, 2, figsize=(11, 6.4))
    fig.subplots_adjust(
        left=0.092, right=0.965, top=0.72, bottom=0.145, wspace=0.73, hspace=0.62
    )
    fig.text(
        0.035,
        0.922,
        "Delta and gamma for a European call",
        fontsize=18,
        color=ink,
        weight="bold",
    )
    fig.text(
        0.035,
        0.865,
        f"Spot {spec.spot:g}   ·   Strike {spec.strike:g}   ·   {12 * spec.time:g} months"
        f"   ·   Volatility {spec.vol:.0%}   ·   Rate {spec.rate:.1%}   ·   Dividend yield {spec.dividend:.0%}",
        fontsize=10.5,
        color=muted,
    )
    fig.text(
        0.035,
        0.79,
        "Standard error by path count",
        fontsize=12,
        color=ink,
        weight="bold",
    )
    fig.text(
        0.517, 0.79, f"Estimates at {n:,} paths", fontsize=12, color=ink, weight="bold"
    )

    for (left, right), (greek, ref) in zip(axes, refs.items()):
        group = df[df["greek"] == greek]
        for ax in (left, right):
            ax.spines[:].set_visible(False)
            ax.tick_params(length=0, colors=muted, labelsize=9, pad=6)
            ax.set_axisbelow(True)
        left.set_title(greek.title(), loc="left", fontsize=11, color=ink)
        left.grid(axis="y", color=grid, linewidth=0.7)
        left.yaxis.set_major_locator(MaxNLocator(4))
        if len(counts) > 1:
            left.set_xscale("log")
        # Keep closely spaced custom counts from generating overlaid labels.
        ticks = [counts[0]]
        for k in counts[1:]:
            if math.log(k / ticks[-1]) >= 0.17 * math.log(n / counts[0]):
                ticks.append(k)
        if ticks[-1] != n:
            ticks[-1] = n
        left.set_xticks(ticks, [f"{k:,}" for k in ticks])
        left.xaxis.set_minor_locator(NullLocator())
        right.axvline(ref, color=muted, linewidth=1, linestyle="--")
        right.set_title(
            f"Black–Scholes {greek}  {ref:.5f}", loc="left", fontsize=11, color=ink
        )
        right.xaxis.set_major_locator(MaxNLocator(4))
        labels = []
        for suffix, (label, color, marker) in methods.items():
            values = group[group["method"] == f"{greek}_{suffix}"].sort_values(
                "N", kind="stable"
            )
            if values.empty:
                continue
            # The two delta curves nearly coincide. Draw the pathwise point
            # inside the square so both estimates remain visible.
            style = {
                "marker": marker,
                "color": color,
                "ms": 7 if suffix == "fd" else 4,
                "markerfacecolor": "none" if suffix == "fd" else color,
                "markeredgewidth": 1.2,
            }
            left.plot(values["N"], values["std_error"], linewidth=1.6, **style)
            last = values.iloc[-1]
            right.errorbar(
                last["estimate"],
                len(labels),
                xerr=1.959963984540054 * last["std_error"],
                linewidth=1.7,
                capsize=3,
                **style,
            )
            labels.append(label)
        left.set_ylim(0, 1.1 * group["std_error"].max() or 1)
        right.set_yticks(range(len(labels)), labels)
        right.set_ylim(len(labels) - 0.55, -0.55)
        right.margins(x=0.12)
    fig.text(
        0.035,
        0.035,
        "Dashed lines mark analytic values. The 95% normal intervals reflect sampling error alone."
        f" Central differences use a ±{spec.bump:.0%} spot change.",
        fontsize=9.3,
        color=muted,
    )
    return fig


def _plot(df: pd.DataFrame, output_png: Path, spec: McSpec = McSpec()) -> None:
    fig = _figure(df, spec)
    try:
        output_png.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output_png, dpi=180)
    finally:
        plt.close(fig)


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Compare simulated call delta and gamma with Black–Scholes."
    )
    ap.add_argument(
        "--fast", action="store_true", help="Use a short path grid for CI/PR workflows."
    )
    ap.add_argument(
        "--paths",
        nargs="*",
        type=int,
        default=[],
        help="Distinct path counts of at least two. Overrides the default grid.",
    )
    ap.add_argument(
        "--seed", type=int, default=2024, help="RNG seed for reproducibility."
    )
    ap.add_argument(
        "--output-csv", default=str(ARTIFACTS_ROOT / "greeks_reliability.csv")
    )
    ap.add_argument(
        "--output-png", default=str(ARTIFACTS_ROOT / "greeks_reliability.png")
    )
    ap.add_argument(
        "--skip-manifest", action="store_true", help="Suppress manifest logging."
    )
    return ap.parse_args()


def _path_grid(args: argparse.Namespace) -> Iterable[int]:
    if args.paths:
        return args.paths
    if args.fast:
        return [1_000, 2_000, 5_000, 10_000, 20_000]
    return [2_000, 5_000, 10_000, 20_000, 40_000, 80_000]


def main() -> None:
    args = _parse_args()
    counts = list(_path_grid(args))
    if any(n < 2 for n in counts):
        raise SystemExit("At least two paths are needed to estimate a standard error.")
    if len(set(counts)) != len(counts):
        raise SystemExit("Supply each path count only once.")
    output_csv = Path(args.output_csv)
    output_png = Path(args.output_png)
    if output_csv.suffix.lower() != ".csv" or output_png.suffix.lower() != ".png":
        raise SystemExit("Choose a .csv table and a .png figure.")
    spec = McSpec()
    rng = np.random.default_rng(args.seed)
    rows: list[dict[str, float]] = []
    for n_paths in counts:
        samples = _simulate(n_paths, rng, spec)
        rows.extend(_summaries(n_paths, samples))

    df = pd.DataFrame(rows).sort_values(["greek", "method", "N"], kind="stable")
    try:
        with stage_report(
            [Path(__file__)],
            [output_csv, output_png],
            write_manifest=not args.skip_manifest,
        ) as (staged, _):
            df.to_csv(staged[output_csv], index=False, float_format="%.8f")
            _plot(df, staged[output_png], spec)
            if not args.skip_manifest:
                _record(
                    args,
                    spec,
                    counts,
                    len(df),
                    output_csv,
                    output_png,
                    staged[MANIFEST_PATH],
                )
    except (ArithmeticError, ValueError, OSError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc

    print(f"Saved Greeks reliability CSV -> {output_csv}")
    print(f"Saved Greeks reliability figure -> {output_png}")


def _record(args, spec, counts, rows, output_csv, output_png, manifest) -> None:
    command = shlex.join([sys.executable] + sys.argv)
    manifest_entry = {
        "command": command,
        "seed": args.seed,
        "fast": bool(args.fast),
        "paths": counts,
        "analytic": _analytic(spec),
        "spec": spec.__dict__,
        "output_csv": str(output_csv),
        "output_png": str(output_png),
        "rows": rows,
    }
    update_run("greeks_reliability", manifest_entry, staged_path=manifest)


if __name__ == "__main__":
    main()
