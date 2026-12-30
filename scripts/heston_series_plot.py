#!/usr/bin/env python3
"""Compare Heston parameters across valuation dates and plot the fit errors.

Supply one normalized CSV per valuation date. All files must refer to the
same underlying for a meaningful comparison. The schema contains no ticker,
so check this before fitting. The default is price loss, as in the table command.

For up to three dates, the figure lists estimates and marks parameters
at the optimizer bounds. Longer series show diamonds at those limits. The
volatility RMSE is unweighted and measured in percentage points. The CSV
also reports the relative error as a percentage (rmspe_vol_pct).

For example, with a local directory named surfaces,
    python scripts/heston_series_plot.py --input-dir surfaces --pattern '*.csv' \
        --output-csv results/series.csv --output-png results/series.png --skip-manifest

Both series commands use the same starting points on every date. A failed
fit or render leaves the preceding report in place. Wait for the command
to finish before opening the report.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from calibrate_heston import _LOWER, _UPPER
from calibrate_heston_series import add_series_options, fit_series
from manifest_utils import ARTIFACTS_ROOT
from matplotlib.ticker import MaxNLocator


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Generate Heston parameter series plot and CSV."
    )
    add_series_options(ap)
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
    return ap.parse_args()


def _limit(index: int, value: float) -> str:
    if math.isclose(value, _LOWER[index], rel_tol=1e-8):
        return "lower limit"
    if math.isclose(value, _UPPER[index], rel_tol=1e-8):
        return "upper limit"
    return ""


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
        "Black–Scholes prices"
        if df["metric"].iloc[0] == "price"
        else "implied volatilities"
    )
    mode = "Fast fit" if df["fast_mode"].iloc[0] else "Full fit"
    title = f"Heston estimates by date\n{mode} to {fit}"
    output_png.parent.mkdir(parents=True, exist_ok=True)

    # For a few dates, show the values and binding constraints directly.
    # Six independent vertical scales can magnify round-off into a trend.
    if len(df) <= 3:
        rows = parameters + [
            ("feller", r"Feller margin $2\kappa\theta - \sigma_v^2$"),
            ("rmse_price", "Price RMSE (price units)"),
            ("iv_points", "Volatility RMSE (percentage points)"),
        ]
        cells = [["Valuation date", *df["date"]]]
        for i, (key, label) in enumerate(rows):
            row = [label]
            for value in df[key]:
                text = f"{value:.5g}"
                if i < len(parameters) and (limit := _limit(i, value)):
                    text += f" ({limit})"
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
            elif cell.get_text().get_text().endswith(" limit)"):
                cell.get_text().set_color("#9e410c")
    else:
        dates = pd.to_datetime(df["date"])
        fig, axes = plt.subplots(
            3, 2, figsize=(10, 8), sharex=True, layout="constrained"
        )
        panels = parameters + [("iv_points", "Volatility RMSE (percentage points)")]
        hit_limit = False
        for i, (ax, (key, label)) in enumerate(zip(axes.flat, panels)):
            values = df[key]
            low, high = values.min(), values.max()
            if i < len(parameters):
                marked = values.map(lambda v: bool(_limit(i, v)))
                ax.plot(dates[~marked], values[~marked], "o", color="#13634d")
                if marked.any():
                    hit_limit = True
                    ax.plot(dates[marked], values[marked], "D", color="#9e410c")
                # A tiny change of the optimizer's last digits should not
                # fill an entire panel. Keep at least 2% of the midrange in
                # view. The table retains the original unrounded values.
                middle = (low + high) / 2
                half = max(abs(middle) * 0.01, 0.6 * (high - low))
                ax.set_ylim(middle - half, middle + half)
            else:
                ax.plot(dates, values, "o", color="#13634d", clip_on=False)
                ax.set_ylim(0, high * 1.1 if high else 0.01)
            ax.set_title(label, loc="left", fontsize=11)
            ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
            ax.ticklabel_format(axis="y", useOffset=False)
            ax.margins(x=0.08)
            ax.grid(axis="y", color="#dde6e3")
            ax.set_axisbelow(True)
            ax.spines[["top", "right"]].set_visible(False)
            for edge in ("left", "bottom"):
                ax.spines[edge].set_color("#94aaa1")
        if hit_limit:
            fig.supxlabel(
                "Diamonds mark estimates at a parameter limit.",
                fontsize=10,
                color="#9e410c",
            )
        first = axes[0, 0].xaxis
        span = (dates.iloc[-1] - dates.iloc[0]).days
        if len(df) <= 5 and dates.diff().dt.days.min() >= 0.18 * span:
            # Short series can show every observed date without crowding.
            axes[0, 0].set_xticks(dates)
        else:
            first.set_major_locator(mdates.AutoDateLocator(minticks=3, maxticks=5))
        first.set_major_formatter(
            mdates.ConciseDateFormatter(first.get_major_locator())
        )

    fig.suptitle(title, fontsize=14)
    try:
        fig.savefig(output_png, dpi=180)
    finally:
        plt.close(fig)


def main() -> None:
    fit_series(_parse_args(), plot=_plot_params)


if __name__ == "__main__":
    try:
        main()
    except (ArithmeticError, ValueError, RuntimeError, OSError) as exc:
        print(f"Heston series failed: {exc}", file=sys.stderr)
        sys.exit(2)
