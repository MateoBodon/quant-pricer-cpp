"""Check Heston call and put prices against two agreeing QuantLib methods.

Use Python 3.12, QuantLib 1.42.1 and pyquant_pricer built from this checkout.
From the repository root, run python -IB python/examples/check_heston.py.
"""

import argparse
import json
import math
import sys
from functools import partial

SPOT = 100.0
QUANTLIB = "1.42.1"
PRICE_TOL = 1e-7
SHAPE_TOL = 1e-8

# The regression grid includes one-day options. The comparison grid changes
# the model parameters and extends the range of strikes and maturities.
FIELDS = ("kappa", "theta", "sigma", "rho", "v0", "rate", "dividend")
GRIDS = {
    "Regression": (
        "2026-01-05",
        (1, 7, 21, 63, 147, 357, 750),
        (65, 70, *range(74, 127, 2), 130, 135),
        {
            "moderate": (2.1, 0.0529, 0.38, -0.55, 0.0324, 0.0375, 0.0125),
            "calm": (3.25, 0.0196, 0.19, -0.23, 0.0144, 0.021, 0.018),
            "skewed": (0.85, 0.0625, 0.72, -0.78, 0.0484, 0.028, 0.007),
            "positive": (1.65, 0.0441, 0.45, 0.47, 0.0576, 0.016, 0.023),
        },
    ),
    "Comparison": (
        "2026-03-02",
        (2, 10, 44, 99, 218, 500, 1095),
        (54, 73, 81, 87, 93, 97, 100, 103, 109, 115, 127, 147, 171),
        {
            "A": (1.82, 0.0484, 0.57, -0.67, 0.0841, 0.029, 0.017),
            "B": (0.53, 0.0121, 0.42, 0.34, 0.0225, -0.008, 0.003),
            "C": (4.6, 0.1024, 0.27, -0.19, 0.0625, 0.052, 0.063),
        },
    ),
}


def engines(ql, today, clock, inputs):
    def curve(rate):
        flat = ql.FlatForward(today, rate, clock, ql.Continuous, ql.Annual)
        return ql.YieldTermStructureHandle(flat)

    kappa, theta, sigma, rho, v0, rate, dividend = inputs
    spot = ql.QuoteHandle(ql.SimpleQuote(SPOT))
    process = ql.HestonProcess(
        curve(rate), curve(dividend), spot, v0, kappa, theta, sigma, rho
    )
    model = ql.HestonModel(process)
    return {
        "adaptive": ql.AnalyticHestonEngine(model, 1e-11, 100000),
        "fitted": ql.ExponentialFittingHestonEngine(model),
        "cosine": ql.COSHestonEngine(model, 20, 2048),
    }


def compare(option, methods, native_price):
    """Use the cosine expansion only if the first two methods cannot agree."""
    errors, estimates = {}, {}

    def evaluate(name, price):
        try:
            value = price()
            if not math.isfinite(value):
                raise ValueError("Nonfinite price")
            return value
        except (RuntimeError, ValueError, ArithmeticError) as exc:
            errors[name] = str(exc)
            return None

    def option_price(engine):
        option.setPricingEngine(engine)
        return option.NPV()

    native = evaluate("native", native_price)
    reference = pair = None
    for name, engine in methods.items():
        value = evaluate(name, partial(option_price, engine))
        # In insertion order, prefer the adaptive estimate whenever it agrees.
        if value is not None:
            for previous, other in estimates.items():
                if other is not None and abs(value - other) <= PRICE_TOL:
                    reference, pair = other, [previous, name]
                    break
        estimates[name] = value
        if pair:
            break
    error = None if native is None or reference is None else abs(native - reference)
    return dict(
        native=native,
        reference=reference,
        abs_error=error,
        quantlib=estimates,
        agreeing_pair=pair,
        errors=errors,
    )


def check_shape(rows, stock_pv, discount):
    """A strike spread cannot pay more than the gap between its strikes."""
    failures = []

    def check(test, side, strikes, excess):
        if excess > SHAPE_TOL:
            item = dict(test=test, side=side, strikes=strikes, excess=excess)
            failures.append(dict(source=source, **item))

    for source in ("native", "reference"):
        prices = {
            (r["side"], r["strike"]): r[source] for r in rows if r[source] is not None
        }

        for side in ("call", "put"):
            call = side == "call"
            curve = sorted((k, v) for (s, k), v in prices.items() if s == side)
            previous_slope = None
            for i, (k, value) in enumerate(curve):
                a, b = stock_pv, k * discount
                if call and ("put", k) in prices:
                    gap = value - prices["put", k] - (a - b)
                    check("parity", "both", [k], abs(gap))
                if not call:
                    a, b = b, a
                floor = max(0, a - b)
                check("price bounds", side, [k], max(floor - value, value - a))
                if i == 0:
                    continue
                prev, old = curve[i - 1]
                slope = (value - old) / (k - prev)
                increase = slope if call else -slope
                check("monotonicity", side, [prev, k], increase)
                check("slope limit", side, [prev, k], -discount - increase)
                # Convexity requires nondecreasing slopes, including across gaps.
                if previous_slope is not None:
                    triple = [curve[i - 2][0], prev, k]
                    check("convexity", side, triple, previous_slope - slope)
                previous_slope = slope
    return failures


def grid_report(ql, qp, date, days, strikes, models):
    today = ql.Settings.instance().evaluationDate
    clock = ql.Actual365Fixed()
    prices, violations = [], []
    sides = (
        ("call", ql.Option.Call, qp.heston_call_analytic),
        ("put", ql.Option.Put, qp.heston_put_analytic),
    )
    for model, inputs in models.items():
        methods = engines(ql, today, clock, inputs)
        h, m = qp.HestonParams(), qp.HestonMarket()
        h.kappa, h.theta, h.sigma, h.rho, h.v0, m.rate, m.dividend = inputs
        m.spot = SPOT
        for day in days:
            expiry = today + day
            m.time = clock.yearFraction(today, expiry)
            rows = []
            for strike in strikes:
                m.strike = strike
                for side, kind, price in sides:
                    payoff = ql.PlainVanillaPayoff(kind, strike)
                    option = ql.VanillaOption(payoff, ql.EuropeanExercise(expiry))
                    result = compare(option, methods, partial(price, m, h))
                    rows.append(
                        dict(model=model, days=day, strike=strike, side=side, **result)
                    )
            prices.extend(rows)
            stock_pv = SPOT * math.exp(-m.dividend * m.time)
            failures = check_shape(rows, stock_pv, math.exp(-m.rate * m.time))
            violations.extend(dict(model=model, days=day, **item) for item in failures)

    errors = [p["abs_error"] for p in prices if p["abs_error"] is not None]
    passed = (
        len(errors) == len(prices)
        and max(errors, default=math.inf) < PRICE_TOL
        and not violations
    )
    summary = dict(
        passed=passed,
        compared=len(errors),
        requested=len(prices),
        max_abs_error=max(errors, default=None),
        outside_tolerance=sum(e >= PRICE_TOL for e in errors),
        refused=sum(p["native"] is None for p in prices),
        unresolved=sum(p["reference"] is None for p in prices),
        cosine_checks=sum("cosine" in p["quantlib"] for p in prices),
    )
    return dict(
        date=date,
        models={k: dict(zip(FIELDS, v)) for k, v in models.items()},
        summary=summary,
        violations=violations,
        prices=prices,
    )


def show(name, grid):
    s = grid["summary"]
    if s["passed"]:
        print(
            f"{name} grid passed for calls and puts on {s['requested'] // 2:,} contracts."
        )
    else:
        print(
            f"{name} grid failed. Compared {s['compared']:,} of {s['requested']:,} prices."
        )
    if s["compared"]:
        matched = (p for p in grid["prices"] if p["abs_error"] is not None)
        worst = max(matched, key=lambda p: p["abs_error"])
        print(
            f"  Largest gap {s['max_abs_error']:.3g} price units "
            f"({worst['model']}, {worst['days']}-day {worst['side']}, strike {worst['strike']})."
        )
    if s["cosine_checks"]:
        print(
            f"  The cosine expansion supplied a third check on {s['cosine_checks']} prices."
        )
    if not s["passed"]:
        print(
            f"  Outside tolerance {s['outside_tolerance']}, refused {s['refused']}, "
            f"unresolved references {s['unresolved']}, curve violations {len(grid['violations'])}."
        )
        print("  Run with --json to inspect each price and exception.")


def main():
    parser = argparse.ArgumentParser(
        description="Check European Heston calls and puts against QuantLib on two fixed grids.",
        epilog="Require two QuantLib methods to agree within 1e-7 price units. "
        "The native price must differ by less than 1e-7. "
        "Price bounds, parity, slope limits, monotonicity and convexity use a 1e-8 tolerance. "
        f"Install this checkout and QuantLib=={QUANTLIB}.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print all inputs, prices, exceptions and violations as JSON",
    )
    args = parser.parse_args()
    try:
        import pyquant_pricer as qp
        import QuantLib as ql
    except ImportError as exc:
        parser.error(f"{exc}. Install this checkout and QuantLib=={QUANTLIB}.")
    if ql.__version__ != QUANTLIB:
        parser.error(f"Found QuantLib {ql.__version__}. Install QuantLib=={QUANTLIB}.")
    with ql.SavedSettings():
        grids = {}
        for name, grid in GRIDS.items():
            ql.Settings.instance().evaluationDate = ql.DateParser.parseISO(grid[0])
            grids[name] = grid_report(ql, qp, *grid)
    if args.json:
        report = dict(
            quantlib=ql.__version__,
            pyquant_pricer=qp.__version__,
            spot=SPOT,
            day_count="Actual/365 Fixed",
            compounding="continuous",
            price_tolerance=PRICE_TOL,
            shape_tolerance=SHAPE_TOL,
            grids=grids,
        )
        json.dump(report, sys.stdout, allow_nan=False, indent=2)
        print()
    else:
        print(f"European Heston prices against QuantLib {QUANTLIB} at spot {SPOT:g}")
        for name, grid in grids.items():
            show(name, grid)
    return int(not all(g["summary"]["passed"] for g in grids.values()))


if __name__ == "__main__":
    sys.exit(main())
