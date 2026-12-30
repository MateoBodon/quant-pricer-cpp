#!/usr/bin/env python3
"""Convert a pair of benchmark files into tables and figures.

Use a fresh output directory for each run. Only a measurement at two
or more thread counts can produce a scaling plot. Keep the raw JSON
private because Google Benchmark may record the machine name.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from benchmark_protocol import (
    METHODS,
    PROTOCOL,
    SOURCE,
    STEPS,
    milliseconds,
    parse_mc,
    positive,
)
from manifest_utils import MANIFEST_PATH, describe_inputs, update_run
from report_files import stage_report


def load_benchmarks(path: Path) -> List[Dict[str, Any]]:
    def unique(items):
        out = dict(items)
        if len(out) != len(items):
            raise ValueError(f"Duplicate field in {path}. Rebuild both benchmarks.")
        return out

    data = json.loads(path.read_text(), object_pairs_hook=unique)
    return data["benchmarks"]


def parse_pde(
    benches: List[Dict[str, Any]]
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    wall_rows: List[Dict[str, Any]] = []
    psor_rows: List[Dict[str, Any]] = []
    order_rows: List[Dict[str, Any]] = []
    names = set()
    for bench in benches:
        name = bench["name"]
        if name in names:
            raise ValueError(f"Repeated PDE result {name}")
        names.add(name)
        elapsed = milliseconds(bench)
        kind, *grid = name.split("/")
        if kind == "BM_PDE_WallTime":
            m, t = map(int, grid)
            wall_rows.append(
                {
                    "space_nodes": m,
                    "time_steps": t,
                    "real_time_ms": elapsed,
                    "price": positive(bench, "price"),
                }
            )
        elif kind == "BM_PSOR_Iterations":
            (omega,) = grid
            psor_rows.append(
                {
                    "omega": int(omega) / 100,
                    "iterations": positive(bench, "psor_iterations"),
                    "residual": positive(bench, "residual"),
                }
            )
        elif kind == "BM_PDE_OrderSlope":
            m, t = map(int, grid)
            order_rows.append(
                {
                    "space_nodes": m,
                    "time_steps": t,
                    "real_time_ms": elapsed,
                    "abs_error": positive(bench, "abs_error"),
                }
            )
        else:
            raise ValueError(f"Unknown PDE benchmark {name}")
    expected = {f"BM_PDE_WallTime/{n+1}/{n}" for n in (100, 200, 320)}
    expected.update(f"BM_PDE_OrderSlope/{n+1}/{n}" for n in (100, 160, 200, 320))
    expected.update(f"BM_PSOR_Iterations/{w}" for w in range(110, 191, 20))
    if names != expected:
        raise ValueError(f"Unexpected PDE grid. Check {sorted(names ^ expected)}")
    wall_df = pd.DataFrame(wall_rows).sort_values("space_nodes")
    psor_df = pd.DataFrame(psor_rows).sort_values("omega")
    order_df = pd.DataFrame(order_rows).sort_values("space_nodes")
    # Both native loops price the same European call. A timing for a
    # different or impossible price cannot support a performance comparison.
    ref = 100 * math.exp(-0.01) * 0.5 * (
        1 + math.erf(0.2 / math.sqrt(2))
    ) - 50 * math.exp(-0.03)
    lower = 100 * (math.exp(-0.01) - math.exp(-0.03))
    errors = order_df.set_index("space_nodes")["abs_error"]
    for row in wall_df.itertuples():
        if not lower <= row.price <= 100 * math.exp(-0.01) or not math.isclose(
            abs(ref - row.price), errors[row.space_nodes], abs_tol=1e-11
        ):
            raise ValueError(
                f"Price and convergence runs disagree at {row.space_nodes} nodes"
            )
    if (psor_df["residual"] > 1e-8).any():
        raise ValueError("PSOR residual exceeds the requested tolerance")
    return wall_df, psor_df, order_df


INK = "#162e43"
BLUE = "#1462a5"
TEAL = "#007163"


def plot_throughput(df: pd.DataFrame, out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(6.4, 3.5), layout="constrained")
    x = df["threads"].to_numpy()
    y = df["pairs_per_sec"].to_numpy() / 1e6
    ax.plot(x, y, "o-", color=BLUE, lw=2)
    ax.plot(x, x * y[0], "--", color="#677783", label="Linear scaling")
    ax.set_xticks(x)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("OpenMP threads")
    ax.set_ylabel("Million antithetic pairs per second")
    ax.set_title(
        "Throughput for a one-step European call", loc="left", color=INK, weight="bold"
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def plot_replicates(df: pd.DataFrame, out_path: Path) -> None:
    # Compare methods within each contract. The numeric labels and zero
    # baseline avoid treating the three very different payoffs as one race.
    fig, axes = plt.subplots(3, 2, figsize=(8.2, 5.4))
    fig.subplots_adjust(
        left=0.285, right=0.98, top=0.79, bottom=0.155, hspace=0.45, wspace=0.18
    )
    fig.text(
        0.03,
        0.94,
        "Precision and time at the same sample size",
        color=INK,
        weight="bold",
        size=15,
    )
    fig.text(
        0.03,
        0.885,
        "Each price averages 16 runs of 4,096 antithetic pairs on one thread.",
        color=INK,
        size=11,
    )
    labels = {
        "European": "European call",
        "Asian": "Asian call",
        "Barrier": "Knock-out call",
    }
    cols = [
        ("std_error", "Standard error of the mean"),
        ("real_time_ms", "Time for 16 runs (ms)"),
    ]
    for i, payoff in enumerate(STEPS):
        block = df.loc[df.payoff == payoff].set_index("method").loc[list(METHODS)]
        left = axes[i, 0]
        left.text(
            -0.81,
            1.02,
            labels[payoff],
            transform=left.transAxes,
            weight="bold",
            color=INK,
            size=11,
        )
        for j, (key, title) in enumerate(cols):
            ax = axes[i, j]
            if not i:
                ax.set_title(
                    title, loc="left", size=11, weight="bold", color=INK, pad=12
                )
            values = block[key].to_numpy()
            ax.barh([1, 0], values, color=[BLUE, TEAL], height=0.54)
            ax.set_ylim(-0.5, 1.5)
            ax.set_xlim(0, values.max() * 1.53)
            ax.set_yticks(
                [1, 0],
                ["Pseudorandom", "Shifted Sobol"] if not j else ["", ""],
                color=INK,
            )
            ax.set_xticks([])
            ax.tick_params(length=0, pad=8)
            ax.spines[:].set_visible(False)
            for position, value in zip([1, 0], values):
                ax.annotate(
                    (
                        f"{value:.3g}"
                        if value >= 0.0001
                        else np.format_float_positional(
                            value, precision=3, unique=False, fractional=False, trim="-"
                        )
                    ),
                    (value, position),
                    xytext=(5, 0),
                    textcoords="offset points",
                    va="center",
                    color=INK,
                    size=10,
                )
    fig.text(
        0.03,
        0.065,
        "Scales differ by contract. The standard error estimates the uncertainty in the mean of 16 prices.",
        size=9.6,
        color=INK,
    )
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def _solver_plot(title: str, x_label: str, y_label: str):
    fig, ax = plt.subplots(figsize=(6.4, 3.65), layout="constrained")
    ax.set_title(title, loc="left", weight="bold", color=INK, pad=12)
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    ax.grid(axis="y", color="#dae2e8", linewidth=0.7)
    ax.spines[["top", "right"]].set_visible(False)
    return fig, ax


def plot_walltime(df: pd.DataFrame, out_path: Path) -> None:
    fig, ax = _solver_plot(
        "Time to price a European call",
        "Spatial nodes × time steps",
        "Elapsed time (ms)",
    )
    ax.plot(df["space_nodes"], df["real_time_ms"], "o-", color=BLUE, lw=2)
    ax.set_xticks(
        df["space_nodes"],
        [f"{r.space_nodes} × {r.time_steps}" for r in df.itertuples()],
    )
    ax.set_ylim(bottom=0)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def plot_psor(df: pd.DataFrame, out_path: Path) -> None:
    fig, ax = _solver_plot(
        "Convergence of the American put solver",
        "Relaxation factor (ω)",
        "Total PSOR iterations",
    )
    ax.plot(df["omega"], df["iterations"], "o-", color=TEAL, lw=2)
    ax.set_xticks(df["omega"])
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter("{x:,.0f}")
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def plot_order(df: pd.DataFrame, out_path: Path) -> None:
    fig, ax = _solver_plot(
        "Price error as the grid is refined",
        "Spatial nodes (log scale)",
        "Absolute price error (log scale)",
    )
    x = df["space_nodes"].to_numpy(dtype=float)
    y = df["abs_error"].to_numpy(dtype=float)
    slope = np.polyfit(np.log(x), np.log(y), 1)[0]
    ax.loglog(
        x, y, "o-", color=BLUE, lw=2, label=f"European call, fitted slope {slope:.2f}"
    )
    ax.loglog(
        x,
        y[0] * (x / x[0]) ** -2,
        "--",
        color="#586a7a",
        label="Second-order reference",
    )
    ax.set_xticks(x, [str(int(v)) for v in x])
    ax.set_yticks([0.0005, 0.001, 0.002, 0.004], ["0.0005", "0.001", "0.002", "0.004"])
    ax.minorticks_off()
    ax.legend(loc="upper right", frameon=False, fontsize=9)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mc-json", default="docs/artifacts/bench/bench_mc.json")
    ap.add_argument("--pde-json", default="docs/artifacts/bench/bench_pde.json")
    ap.add_argument("--out-dir", default="docs/artifacts/bench")
    args = ap.parse_args(argv)
    try:
        _report(Path(args.out_dir), Path(args.mc_json), Path(args.pde_json))
    except (ArithmeticError, ValueError, OSError, RuntimeError) as exc:
        ap.error(str(exc))


def _report(out_dir: Path, mc_json: Path, pde_json: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    inputs = [
        mc_json,
        pde_json,
        root / "benchmarks/bench_mc.cpp",
        root / "benchmarks/bench_pde.cpp",
        root / "scripts/benchmark_protocol.py",
        Path(__file__),
    ]
    initial = describe_inputs(inputs)
    throughput_df, prices_df = parse_mc(load_benchmarks(mc_json))
    wall_df, psor_df, order_df = parse_pde(load_benchmarks(pde_json))

    outputs = {
        "bench_mc_pairs": (
            throughput_df,
            plot_throughput if len(throughput_df) > 1 else None,
        ),
        "bench_mc_replicates": (prices_df, plot_replicates),
        "bench_pde_walltime": (wall_df, plot_walltime),
        "bench_psor_iterations": (psor_df, plot_psor),
        "bench_pde_order": (order_df, plot_order),
    }
    tables = [out_dir / f"{name}.csv" for name in outputs]
    figures = [
        out_dir / f"{name}.png" for name, (_, render) in outputs.items() if render
    ]
    # A serial run produces no scaling figure. Even an unlisted figure
    # from the last run can mislead readers opening this directory.
    if out_dir.exists():
        for path in out_dir.iterdir():
            if not path.name.lower().startswith("bench_"):
                continue
            if path.suffix.lower() not in {".csv", ".png", ".json"}:
                continue
            if path.suffix.lower() == ".json" and path.resolve() in {
                mc_json.resolve(),
                pde_json.resolve(),
            }:
                continue
            raise FileExistsError(
                f"{path} belongs to an earlier run. Choose a fresh --out-dir."
            )
    with stage_report(inputs, [*tables, *figures], write_manifest=True) as (
        staged,
        sources,
    ):
        if initial != sources:
            raise ValueError("The benchmark inputs changed while reading them")
        # The tables carry the source digest without the host metadata.
        for frame in (throughput_df, prices_df):
            frame[SOURCE] = sources[0]["sha256"]
        for name, (table, render) in outputs.items():
            table.to_csv(staged[out_dir / f"{name}.csv"], index=False)
            if render:
                render(table, staged[out_dir / f"{name}.png"])
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "protocol": PROTOCOL,
            "inputs": sources,
            "csv": [str(p) for p in tables],
            "figures": [str(p) for p in figures],
        }
        update_run(
            "benchmarks",
            payload,
            append=True,
            id_field="timestamp",
            staged_path=staged[MANIFEST_PATH],
        )
    print(f"Wrote {len(tables)} tables and {len(figures)} figures under {out_dir}")


if __name__ == "__main__":
    main()
