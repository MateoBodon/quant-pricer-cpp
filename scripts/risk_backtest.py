#!/usr/bin/env python3
"""Check daily normal VaR forecasts against realized returns.

Supply a CSV with one decimal return in the ret column per consecutive session,
oldest first. A date column is optional. The first 250 rows set the first forecast.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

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
    df = pd.read_csv(returns_csv, skip_blank_lines=False)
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
        dates = pd.to_datetime(df["date"], errors="raise")
        if (
            dates.isna().any()
            or not dates.is_monotonic_increasing
            or not dates.is_unique
        ):
            raise ValueError("Return dates must be present and strictly increasing")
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


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--alpha", type=float, default=0.99, help="VaR confidence level")
    ap.add_argument("--horizon", type=int, choices=(1,), default=1, help="one session")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    try:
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
    except (ValueError, OSError) as error:
        ap.error(str(error))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print("Wrote", args.out)


if __name__ == "__main__":
    main()
