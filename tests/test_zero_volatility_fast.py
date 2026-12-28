"""Check the public zero-volatility portfolio API by differencing cash flows."""

from __future__ import annotations

import argparse
import json
import math
import sys
from decimal import Decimal, localcontext
from itertools import product
from pathlib import Path

import numpy as np

COLUMNS = ("price", "value", "delta", "gamma", "vega", "theta", "rho")
TOL = 1e-10


def positions():
    carry = (
        (-0.03, 0.01),
        (0.02, 0.02),
        (0.05, 0.01),
        (0.0, 0.0),
        (0.01, 0.05),
        (0.02, -0.02),
    )
    return [
        (sign, qty, spot, 100, rate, div, 0, time)
        for sign, qty, spot, (rate, div), time in product(
            (1, -1), (1, -2.5), (80, 98, 100, 102, 120), carry, (1 / 365, 0.5, 1, 5)
        )
    ]


def reference(row):
    # Exercise the discounted cash flows directly, without d1/d2 or a pricer.
    sign, qty, spot, strike, rate, div, _, time = map(Decimal, row)

    def payoff(s=spot, r=rate, t=time):
        spread = s * (-div * t).exp() - strike * (-r * t).exp()
        return max(Decimal(0), sign * spread)

    h = Decimal("1e-18")
    price = payoff()
    delta = (payoff(s=spot + h) - payoff(s=spot - h)) / (2 * h)
    theta = (payoff(t=time - h) - payoff(t=time + h)) / (2 * h)
    rho = (payoff(r=rate + h) - payoff(r=rate - h)) / (2 * h)

    # Exact ties on this grid have S=K and r=q. Here the price for sigma>0
    # is prepaid spot times erf(sigma*sqrt(T/8)). Its right slope is finite.
    # Gamma at the kink has no finite derivative. The API returns zero there.
    tied = spot == strike and rate == div
    vega = (
        spot * (-div * time).exp() * time.sqrt() / Decimal(math.tau).sqrt()
        if tied
        else 0
    )
    return price, qty * price, qty * delta, 0, qty * vega, qty * theta, qty * rho


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module-dir", type=Path, help="default: installed wheel")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    if args.module_dir:
        sys.path.insert(0, str(args.module_dir.resolve()))
    import pyquant_pricer as qp

    if (
        args.module_dir
        and Path(qp.__file__).resolve().parent != args.module_dir.resolve()
    ):
        raise ImportError(
            "requested module directory does not contain the loaded binding"
        )
    rows = positions()
    with localcontext() as context:
        context.prec = 70
        expected = np.array([reference(row) for row in rows], dtype=np.float64)
    result = qp.bs_portfolio_risk(np.array(rows, dtype=np.float64))
    actual = np.asarray(result["position_metrics"])
    if tuple(result["position_columns"]) != COLUMNS or actual.shape != expected.shape:
        raise ValueError("unexpected portfolio output layout")
    if not np.isfinite(actual).all():
        raise ValueError("non-finite output on deterministic inputs")

    error = np.abs(actual - expected)
    failed = error > np.maximum(TOL, TOL * np.abs(expected))
    tied = np.array([s == k and r == q for _, _, s, k, r, q, _, _ in rows])
    metrics = {}
    for col, name in enumerate(COLUMNS):
        idx = int(error[:, col].argmax())
        metrics[name] = {
            "failures": int(failed[:, col].sum()),
            "max_abs_error": float(error[idx, col]),
            "worst_input": rows[idx],
            "actual": float(actual[idx, col]),
            "expected": float(expected[idx, col]),
        }
    report = {
        "protocol": "zero_volatility_cash_flows_v1",
        "positions": len(rows),
        "failed_positions": int(failed.any(axis=1).sum()),
        "tie_positions": int(tied.sum()),
        "failed_tie_positions": int(failed[tied].any(axis=1).sum()),
        "tolerance_absolute_or_relative": TOL,
        "metrics": metrics,
    }
    if args.json_out:
        args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"zero volatility: {report['failed_positions']} of {len(rows)} rows failed")
    for name, values in metrics.items():
        if values["failures"]:
            print(name, values)
    return int(failed.any())


if __name__ == "__main__":
    raise SystemExit(main())
