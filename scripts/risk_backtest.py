#!/usr/bin/env python3
"""Check daily normal VaR forecasts against realized returns.

Supply a CSV with one decimal return in the ret column per consecutive session,
oldest first. For dated results include one date per row in YYYY-MM-DD
format. The first 250 rows set the first forecast.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd
from report_files import stage_report

WINDOW = 250


def _confidence(alpha):
    if not 0 < alpha < 1:
        raise ValueError("VaR confidence must lie strictly between zero and one")


def kupiec_pvalue(num_obs: int, num_exceed: int, alpha: float) -> float:
    """Asymptotic chi-square tail for the likelihood ratio of the breach count."""
    _confidence(alpha)
    if num_obs < 1 or not 0 <= num_exceed <= num_obs:
        raise ValueError("Invalid observation or breach count")

    def term(count, probability):
        expected = num_obs * probability
        if count == 0:
            return expected
        # The linear terms cancel between the hit and non-hit cells. Removing
        # them before addition keeps near-equal counts accurate.
        delta = count - expected
        if abs(delta) < 0.5 * expected:
            return max(0.0, count * math.log1p(delta / expected) - delta)
        return count * (math.log(count) - math.log(expected)) - delta

    half_lr = term(num_obs - num_exceed, alpha) + term(num_exceed, 1 - alpha)
    return math.erfc(math.sqrt(max(0.0, half_lr)))


def rolling_forecasts(returns_csv, alpha):
    """Use yesterday's window and today's return. Retain the original row indices."""
    _confidence(alpha)
    # Inspect the original names before pandas renames a second "ret" to
    # "ret.1". A join can otherwise silently select the wrong series.
    cursor = returns_csv.tell() if hasattr(returns_csv, "tell") else None
    header = pd.read_csv(
        returns_csv, header=None, nrows=1, dtype=str, keep_default_na=False
    ).iloc[0]
    if cursor is not None:
        returns_csv.seek(cursor)
    for name in ("ret", "date"):
        if (header == name).sum() > 1:
            raise ValueError(f"Duplicate {name} column. Supply one series per file.")
    df = pd.read_csv(
        returns_csv,
        skip_blank_lines=False,
        dtype={"date": str},
        float_precision="round_trip",
    )
    if not isinstance(df.index, pd.RangeIndex):
        raise ValueError("Each row needs the same number of fields as the header")
    if "ret" not in df or df.empty:
        raise ValueError("Supply at least one row with a ret column")
    if pd.api.types.is_bool_dtype(df["ret"]):
        raise ValueError("Expected decimal returns in the ret column")
    ret = pd.to_numeric(df["ret"], errors="raise").astype(float)
    if not np.isfinite(ret).all():
        raise ValueError(
            "Missing or nonfinite return. Supply consecutive observations."
        )
    if "date" in df:
        # Numeric calendar labels otherwise become nanoseconds since 1970.
        dates = pd.to_datetime(df["date"], format="ISO8601", errors="raise")
        if (
            not df["date"]
            .str.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{8}", na=False)
            .all()
        ):
            raise ValueError("Use one calendar date per session, in YYYY-MM-DD format")
        if (
            dates.isna().any()
            or not dates.is_monotonic_increasing
            or not dates.is_unique
        ):
            raise ValueError("Return dates must be present and strictly increasing")
        df["date"] = dates
    df["ret"] = ret
    z = NormalDist().inv_cdf(alpha)
    var = np.full(len(df), np.nan)
    hits = np.full(len(df), np.nan)
    values = ret.to_numpy()
    for i in range(WINDOW, len(df)):
        past = values[i - WINDOW : i]
        with np.errstate(over="ignore", invalid="ignore"):
            threshold = z * past.std(ddof=1) - past.mean()
        if not math.isfinite(threshold):
            raise ValueError(f"Nonfinite VaR at observation {i}")
        var[i] = threshold
        hits[i] = float(-values[i] > threshold)
    df["var"] = var
    df["exc"] = hits
    return df


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", required=True, type=Path)
    ap.add_argument("--alpha", type=float, default=0.99, help="VaR confidence level")
    ap.add_argument("--horizon", type=int, choices=(1,), default=1, help="one session")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        with stage_report([args.csv], [args.out]) as (paths, _):
            df = rolling_forecasts(args.csv, args.alpha)
            n = len(df) - WINDOW
            if n < 1:
                raise ValueError(
                    f"Supply {WINDOW} prior returns and at least one observation to score"
                )
            x = int(df["exc"].iloc[WINDOW:].sum())
            result = {
                "alpha": args.alpha,
                "obs": n,
                "exceptions": x,
                "kupiec_pvalue": kupiec_pvalue(n, x, args.alpha),
                "method": "normal-250-sample-sd-v2",
                "horizon": args.horizon,
            }
            paths[args.out].write_text(
                json.dumps(result, indent=2, allow_nan=False) + "\n"
            )
    except (ValueError, OSError, ArithmeticError) as error:
        ap.error(str(error))
    print("Wrote", args.out)


if __name__ == "__main__":
    main()
