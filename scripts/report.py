#!/usr/bin/env python3
"""Compare one-day losses with rolling normal value at risk (VaR).

Supply one row per consecutive session, oldest first. In the ret column,
0.01 means a 1% gain. The first 250 returns set the forecast for session
251. Count a breach when the loss (minus the return) exceeds the forecast.
A tie does not count. Use a date column in YYYY-MM-DD format to label
the chart by date. Without dates the chart uses the original row numbers,
starting at zero.

    python scripts/report.py --returns-csv returns.csv --alpha 0.99 \\
        --output-png build/loss.png --observations-csv build/daily.csv

For Heston fits use scripts/calibrate_heston.py for one date or
scripts/heston_series_plot.py for several dates. The retired options and
risk PDF generator remains at commit 2bc7c4f3be2d830a7a6443b155d2c1c8f9eb471c.
"""

import argparse
from decimal import Decimal
from os import PathLike
from pathlib import Path

from report_files import stage_report


def build_var_plot(returns_csv, out_png, alpha=0.99):
    """Draw the series, retaining the warm-up view for short inputs."""
    from risk_backtest import rolling_forecasts

    if isinstance(returns_csv, (str, PathLike)) and isinstance(
        out_png, (str, PathLike)
    ):
        target = Path(out_png)
        with stage_report([Path(returns_csv)], [target]) as (paths, _):
            count, tests = _draw(
                rolling_forecasts(returns_csv, alpha), paths[target], alpha
            )
    else:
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
    import matplotlib.dates as mdates

    fig, ax = plt.subplots(figsize=(8.6, 4.35))
    has_dates = "date" in df
    x = df["date"] if has_dates else df.index
    point = "o" if len(df) == 1 else None
    if exc_seq:
        ax.plot(
            x,
            df["var"],
            marker=point,
            markerfacecolor="none",
            markersize=10,
            markeredgewidth=1.5,
            color="#185891",
            linewidth=1.75,
            zorder=2.5,
            label=f"{confidence} VaR",
        )
    ax.plot(
        x,
        -df["ret"],
        marker="o",
        linestyle="none",
        markersize=4 if len(df) < 160 else 2.7,
        color="#647485",
        alpha=0.78,
        label="Loss",
    )
    hits = df["exc"] == 1.0
    ax.scatter(
        x[hits],
        -df.loc[hits, "ret"],
        color="#b13b21",
        s=28,
        zorder=3,
        label="Above VaR" if any(exc_seq) else "_nolegend_",
    )
    ax.axhline(0, lw=0.8, color="#778893", zorder=0.5)
    if not exc_seq:
        title = f"A VaR forecast needs {window} prior returns"
    elif len(exc_seq) == 1:
        title = (
            "The loss exceeded the VaR threshold"
            if exc_seq[0]
            else "The loss stayed within the VaR threshold"
        )
    elif not any(exc_seq):
        title = f"No losses exceeded VaR in {len(exc_seq):,} sessions"
    else:
        title = f"Losses exceeded VaR in {sum(exc_seq):,} of {len(exc_seq):,} sessions"
    fig.text(0.035, 0.917, title, size=15, weight="bold", color="#142e42")
    if exc_seq:
        subtitle = f"Each forecast uses the previous {window} returns and assumes a normal distribution."
        fig.text(0.035, 0.857, subtitle, size=10.5, color="#334e62")
    ax.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, 1.0),
        ncol=3,
        frameon=False,
        borderaxespad=0.1,
        handlelength=2,
        columnspacing=2,
    )
    if has_dates:
        # Show the actual first and last sessions. Calendar ticks just
        # outside the observations can suggest an extra year of coverage.
        start, end = x.iloc[0], x.iloc[-1]
        if len(x) == 1:
            ticks = [start]
        elif len(x) <= 5 and x.diff().dt.days.min() >= 0.18 * (end - start).days:
            ticks = list(x)
        else:
            dates = mdates.date2num(x)
            span = dates[-1] - dates[0]
            locator = mdates.AutoDateLocator(minticks=3, maxticks=10)
            auto = locator.tick_values(start.to_pydatetime(), end.to_pydatetime())
            ticks = [start]
            for day in auto:
                # Use the first observation on or after each calendar break.
                if day <= dates[0] or day >= dates[-1]:
                    continue
                i = int(dates.searchsorted(day))
                if (x.iloc[i] - ticks[-1]).days >= 0.18 * span and dates[-1] - dates[
                    i
                ] >= 0.18 * span:
                    ticks.append(x.iloc[i])
            ticks.append(end)
        ax.set_xticks(ticks, [f"{v.day} {v:%b %Y}" for v in ticks])
    else:
        if len(df) == 1:
            ax.set_xticks(df.index)
        else:
            ax.xaxis.get_major_locator().set_params(integer=True)
        ax.set_xlabel("Session index")
    ax.margins(x=0.02 if len(df) > 10 else 0.09, y=0.1)
    ax.set_ylabel("Loss (−return)")
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#dbe2e9", linewidth=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    for edge in ("left", "bottom"):
        ax.spines[edge].set_color("#aab9c8")
    # Identify an observed session without drawing an arrow across a dense series.
    footer = None
    if any(exc_seq):
        worst = (-df["ret"] - df["var"]).idxmax()
        row = df.loc[worst]
        where = (
            f"{row['date'].day} {row['date']:%b %Y}"
            if has_dates
            else f"session {worst:,}"
        )
        loss, limit = -row["ret"], row["var"]
        for digits in range(2, 7):
            values = [f"{v:.{digits}%}" for v in (loss, limit)]
            if values[0] != values[1]:
                break
        footer = (
            f"The largest gap above VaR came on {where}."
            if sum(exc_seq) > 1
            else f"The breach came on {where}."
        )
        if values[0] != values[1]:
            footer += f" The loss was {values[0]} against a threshold of {values[1]}."
        else:
            footer += " The difference is below 0.000001 percentage points."
    if footer:
        fig.text(0.035, 0.034, footer, fontsize=10.5, color="#283f54")
    try:
        plt.tight_layout(rect=(0, 0.069 if footer else 0, 1, 0.84), pad=1.35)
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
    parser.add_argument(
        "--observations-csv",
        type=Path,
        help="Save each scored session, its loss, the forecast and the breach flag.",
    )
    args = parser.parse_args(argv)
    target = args.output_png or args.artifacts_dir / "var_backtest.png"
    if target.suffix.lower() != ".png":
        parser.error("Choose a PNG destination ending in .png")
    try:
        from risk_backtest import WINDOW, rolling_forecasts

        table = args.observations_csv
        if table is not None and table.suffix.lower() != ".csv":
            parser.error("Choose a table name ending in .csv")
        outputs = [target] if table is None else [target, table]
        with stage_report([args.returns_csv], outputs) as (paths, _):
            df = rolling_forecasts(args.returns_csv, args.alpha)
            if len(df) <= WINDOW:
                parser.error(
                    f"Supply {WINDOW} prior returns and at least one observation to score"
                )
            count, tests = _draw(df, paths[target], args.alpha)
            if table is not None:
                fields = ["date"] if "date" in df else []
                daily = df.iloc[WINDOW:][fields + ["ret", "var", "exc"]].copy()
                daily.insert(len(fields) + 1, "loss", -daily["ret"])
                daily["breach"] = daily.pop("exc").astype(int)
                daily.to_csv(
                    paths[table], index_label="session", date_format="%Y-%m-%d"
                )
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
    if table is not None:
        print("Wrote", table)


if __name__ == "__main__":
    import os

    os.environ.setdefault("MPLBACKEND", "Agg")
    main()
