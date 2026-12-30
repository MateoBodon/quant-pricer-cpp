"""Invert the two prices that bracket a rounded Black–Scholes call.

The chart uses the compiled Python extension. Run this file after installing
the source checkout. Use --check to compare the entire figure with the library
or --json to regenerate the data embedded in the HTML.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pyquant_pricer as qp

TERMS = (100, 90, 0, 0)  # Spot, strike, rate, dividend yield
VOL = 0.20
FLOOR = Decimal(10)
CHART = Path(__file__).resolve().parents[2] / "docs/images/implied-volatility.html"


def prices(days: int) -> dict:
    years = days / 365
    call = qp.bs_call(*TERMS, VOL, years)
    # The put gives the time value even when the call rounds to its intrinsic value.
    time_value = qp.bs_put(*TERMS, VOL, years)
    if not math.isclose(call, 10 + time_value, rel_tol=1e-15):
        raise ArithmeticError(f"Put-call parity failed at {days} days")
    row = {"days": days, "timeValue": float(f"{time_value:.10g}")}
    for digits in (2, 4, 6):
        tick = Decimal(1).scaleb(-digits)
        quote = Decimal.from_float(call).quantize(tick, rounding=ROUND_HALF_UP)
        low = max(FLOOR, quote - tick / 2)
        high = quote + tick / 2
        bounds = []
        for price in (low, high):
            iv = qp.bs_iv_call(*TERMS, years, float(price))
            if not math.isfinite(iv):
                raise ArithmeticError(f"Cannot invert {price} at {days} days")
            check = qp.bs_call(*TERMS, iv, years)
            # The price lies in [10, 11). A binary64 price step here is 8 ε.
            if abs(check - float(price)) > 32 * sys.float_info.epsilon:
                raise ArithmeticError(f"Repricing failed at {days} days")
            bounds.append(iv)
        if not bounds[0] <= VOL < bounds[1]:
            raise ArithmeticError(f"Input volatility outside interval at {days} days")
        row[str(digits)] = [str(quote), *(round(100 * v, 8) for v in bounds)]
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = [prices(d) for d in range(1, 31)]
    if args.json:
        print(json.dumps(data, separators=(",", ":"), allow_nan=False))
    elif args.check:
        text = CHART.read_text(encoding="utf-8")
        embedded = text.split('<script id="prices" type="application/json">', 1)[1]
        if json.loads(embedded.split("</script>", 1)[0]) != data:
            raise AssertionError("The figure and the installed library differ")
        print("All displayed prices and interval endpoints agree.")
    else:
        print("Seven days to expiry. Annual volatility before rounding is 20%.")
        for digits in ("2", "4", "6"):
            price, low, high = data[6][digits]
            print(f"Price {price} gives a range from {low:.5f}% to {high:.5f}%.")
        print("Upper limits are excluded. Percentages are rounded.")


if __name__ == "__main__":
    main()
