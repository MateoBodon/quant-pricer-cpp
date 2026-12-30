#!/usr/bin/env python3
"""Compare one-day losses with rolling normal value at risk (VaR).

Supply one row per consecutive session, oldest first. In the ret column,
0.01 means a 1% gain. The first 250 returns set the forecast for session
251. Count a breach when the loss (minus the return) exceeds the forecast.
A tie does not count. The chart numbers sessions from zero.

    python scripts/report.py --returns-csv returns.csv --alpha 0.99 \\
        --output-png reports/_runs/var_backtest.png

For Heston fits use scripts/calibrate_heston.py for one date or
scripts/heston_series_plot.py for several dates. The retired options and
risk PDF generator remains at commit 2bc7c4f3be2d830a7a6443b155d2c1c8f9eb471c.
"""

import argparse
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory


def build_var_plot(returns_csv, out_png, alpha=0.99):
    """Draw the series, retaining the warm-up view for short inputs."""
    from risk_backtest import rolling_forecasts

    count, tests = _draw(rolling_forecasts(returns_csv, alpha), out_png, alpha)
    if tests:
        print(count, tests)


def _draw(df, out_png, alpha):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter
    from risk_backtest import WINDOW as window

    confidence = f"{Decimal(str(alpha)):%}"
    exc_seq = [int(x) for x in df["exc"].iloc[window:]]
    stats = None
    try:
        import pyquant_pricer as qp  # type: ignore
    except ModuleNotFoundError as error:
        if error.name != "pyquant_pricer":
            raise
    else:
        if len(exc_seq) >= 2:
            if getattr(qp, "coverage_uses_confidence_v2", False) is not True:
                raise RuntimeError(
                    "Rebuild pyquant_pricer from this checkout. Older modules can "
                    "interpret VaR confidence as the breach probability."
                )
            stats = qp.kupiec_christoffersen(exc_seq, alpha)
    if exc_seq:
        df = df.iloc[window:]  # Compare losses only where a forecast exists.
    fig, ax = plt.subplots(figsize=(8, 3.5))
    point = "o" if len(df) == 1 else None
    ax.plot(
        df["var"],
        marker=point,
        markerfacecolor="none",
        markersize=9,
        markeredgewidth=1.5,
        color="#185891",
        linewidth=1.7,
        zorder=2.5,
        label=f"{confidence} VaR",
    )
    ax.plot(-df["ret"], marker=point, color="#647485", linewidth=1, label="Loss")
    ax.scatter(
        df.index[df["exc"] == 1.0],
        -df.loc[df["exc"] == 1.0, "ret"],
        color="#b53022",
        s=26,
        zorder=3,
        label="Exceptions" if any(exc_seq) else "_nolegend_",
    )
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1), ncol=3, frameon=False)
    ax.set_title(
        (
            f"One-day normal VaR from the previous {window} returns"
            if exc_seq
            else f"A one-day VaR forecast needs {window} prior returns"
        ),
        pad=28,
    )
    if len(df) == 1:
        ax.set_xticks(df.index)
    else:
        ax.xaxis.get_major_locator().set_params(integer=True)
    ax.set_xlabel("Session index")
    ax.set_ylabel("Loss (−return)")
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_axisbelow(True)
    ax.grid(axis="y", alpha=0.25)
    ax.spines[["top", "right"]].set_visible(False)
    try:
        plt.tight_layout()
        plt.savefig(out_png, dpi=180)
    finally:
        plt.close(fig)

    if len(exc_seq) == 1:
        outcome = "exceeded" if exc_seq[0] else "did not exceed"
        count = f"The loss {outcome} the {confidence} VaR."
    else:
        count = (
            f"Loss exceeded the {confidence} VaR in "
            f"{sum(exc_seq)} of {len(exc_seq)} sessions."
        )
    tests = None
    if stats is not None:
        tests = (
            f"Asymptotic tests give frequency p={stats.p_pof:.3g}, "
            f"independence p={stats.p_ind:.3g}, combined p={stats.p_cc:.3g}."
        )
    return count, tests


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument("--returns-csv", "--returns_csv", type=Path, required=True)
    parser.add_argument(
        "--alpha", type=float, default=0.99, help="VaR confidence (default 0.99)"
    )
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output-png", type=Path, help="Write the chart here.")
    destination.add_argument(
        "--artifacts-dir",
        "--artifacts_dir",
        type=Path,
        help="Write var_backtest.png in this directory.",
    )
    args = parser.parse_args(argv)
    target = args.output_png or args.artifacts_dir / "var_backtest.png"
    if target.suffix.lower() != ".png":
        parser.error("Choose a PNG destination ending in .png")
    try:
        from risk_backtest import WINDOW, rolling_forecasts

        if target.exists() and target.samefile(args.returns_csv):
            parser.error("Choose an output file different from the returns CSV")
        df = rolling_forecasts(args.returns_csv, args.alpha)
        if len(df) <= WINDOW:
            parser.error(
                f"Supply {WINDOW} prior returns and at least one observation to score"
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        # A failed render must leave a previous chart intact.
        with TemporaryDirectory(dir=target.parent) as scratch:
            chart = Path(scratch) / "var.png"
            count, tests = _draw(df, chart, args.alpha)
            chart.replace(target)
    except (OSError, ValueError, ArithmeticError, RuntimeError, ImportError) as exc:
        parser.error(str(exc))

    print(count)
    if tests:
        print(tests, "Sparse transitions can make these p-values unreliable.")
    elif len(df) == WINDOW + 1:
        print("The independence test requires at least two forecasts.")
    else:
        print("Build pyquant_pricer from this checkout to include coverage tests.")
    print("Wrote", target)


if __name__ == "__main__":
    import os

    os.environ.setdefault("MPLBACKEND", "Agg")
    main()
