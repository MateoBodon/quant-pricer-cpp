#!/usr/bin/env python3
"""Bound the price of a one-year call on the arithmetic mean of stock prices.

Spot and strike are 100. Volatility is 20%, the rate is 2%, and there are
no dividends. Average equally spaced closes through expiry, excluding today.
See docs/Asian.md for the construction and error accounting.
"""
from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys

import numpy as np
from scipy.special import ndtr, ndtri

SPOT = STRIKE = 100.0
RATE, DIVIDEND, VOL, TENOR = 0.02, 0.0, 0.2, 1.0
RESOLUTIONS = (128, 256, 512, 1024, 2048)


def _bin_laws(nodes, weights, cuts, drift, width):
    """Bin probabilities and first moments of (1 + X) R for a discrete X."""
    loc = np.log1p(nodes) + drift
    mass = weights * np.exp(loc + width**2 / 2)
    mid = len(cuts) // 2
    side = np.ones(len(cuts))
    side[mid:] = -1
    z = np.log(cuts) / width
    cdf = np.empty_like(cuts)
    moment = np.empty_like(cuts)
    # Evaluate survival probabilities on the right. Subtracting two CDFs
    # close to one would destroy the first moments in the distant tail.
    for i in range(0, len(cuts), 128):
        sl = slice(i, i + 128)
        sign = side[sl, None]
        d = z[sl, None] - loc[None, :] / width
        cdf[sl] = ndtr(sign * d) @ weights
        moment[sl] = ndtr(sign * (d - width)) @ mass

    def differences(cumulative, total):
        left = cumulative[:mid]
        right = cumulative[mid:]
        return np.r_[
            np.diff(left, prepend=0.0),
            total - left[-1] - right[0],
            -np.diff(right, append=0.0),
        ]

    return differences(cdf, weights.sum()), differences(moment, mass.sum())


def _compress(cuts, prob, moment, upper):
    """Replace each bin by its mean or by a weighted pair of endpoints."""
    lo = np.r_[0.0, cuts]
    hi = np.r_[cuts, np.inf]
    if not (
        np.all(prob > 0) and np.all(lo * prob <= moment) and np.all(moment <= hi * prob)
    ):
        raise ArithmeticError("Invalid bin probability or first moment")
    if not upper:
        return moment / prob, prob, 0.0
    right = (moment[:-1] - lo[:-1] * prob[:-1]) / np.diff(lo)
    weights = prob.copy()
    weights[:-1] -= right
    weights[1:] += right
    # Replace the final, unbounded bin by its left endpoint. Charge the
    # complete expected excess separately, carried to the final fixing.
    return lo, weights, moment[-1] - lo[-1] * prob[-1]


def _estimate(steps: int, resolution: int, upper: bool) -> float:
    # X_j = (1 + X_{j-1}) R_j has the distribution of the sum of the
    # normalized fixings. This reverses the independent increments in law.
    # Every multiplier has E[R] = carry and log variance width**2.
    dt = TENOR / steps
    width = VOL * math.sqrt(dt)
    growth = (RATE - DIVIDEND) * dt
    carry = math.exp(growth)
    drift = growth - width**2 / 2
    # Use wider bins in the tails, with two extra cuts. No paths are
    # discarded. This choice changes the gap between the two bounds.
    levels = np.r_[
        -7.0, math.sqrt(3) * ndtri(np.arange(1, resolution) / resolution), 7.0
    ]
    nodes, weights = np.array([0.0]), np.array([1.0])
    excess = mean = 0.0
    for j in range(1, steps):
        mean = (1 + mean) * carry
        # Linearizing the average gives this scale for placing the cuts.
        # Each transition below still uses the full lognormal law.
        scale = width * math.sqrt((j + 1) * (2 * j + 1) / (6 * j))
        cuts = mean * np.exp(scale * levels - 0.5 * scale**2)
        probability, moment = _bin_laws(nodes, weights, cuts, drift, width)
        nodes, weights, lost = _compress(cuts, probability, moment, upper)
        excess = carry * excess + lost
        if (
            np.any(weights < 0)
            or abs(weights.sum() - 1) > 2e-12
            or abs(weights @ nodes + excess - mean) > 2e-12 * mean
        ):
            raise ArithmeticError("Mass or first moment drifted")

    # Integrate the last multiplier analytically. The strike on the sum
    # of normalized fixings is n, since spot and strike both equal 100.
    strike = steps * STRIKE / SPOT
    d = (np.log1p(nodes) + drift - math.log(strike)) / width
    payoff = (1 + nodes) * carry * ndtr(d + width) - strike * ndtr(d)
    return float(
        SPOT * math.exp(-RATE * TENOR) * (weights @ payoff + carry * excess) / steps
    )


def bounds(steps: int, resolution: int) -> tuple[float, float]:
    """Return numerical endpoints for the fixed contracts in this example.

    The inequalities hold in exact arithmetic. Floating-point evaluation
    of the normal probabilities and moment sums is not interval arithmetic.
    """
    if steps not in (1, 2, 12, 64) or resolution not in RESOLUTIONS:
        raise ValueError("Use 1, 2, 12 or 64 fixings and a supported resolution")
    lower = _estimate(steps, resolution, False)
    upper = _estimate(steps, resolution, True)
    if not (0 <= lower <= upper <= 100):
        raise ArithmeticError("Invalid price range")
    return lower, upper


def rmse_range(
    mean: float, sd: float, runs: int, low: float, high: float
) -> tuple[float, float]:
    """Smallest and largest run RMSE over a closed reference interval."""
    if (
        not all(math.isfinite(v) for v in (mean, sd, low, high))
        or low > high
        or sd < 0
        or runs < 2
    ):
        raise ValueError(
            "Expected an ordered price range and a sample standard deviation"
        )
    residual = sd * math.sqrt((runs - 1) / runs)
    near = max(low - mean, 0.0, mean - high)
    far = max(high - mean, mean - low)
    upper = math.hypot(far, residual)
    if not math.isfinite(upper):
        raise ArithmeticError("Pricing error exceeds floating-point range")
    return math.hypot(near, residual), upper


def _samples(stream):
    """Read the unmodified output of benchmarks/asian_samples.cpp."""
    reader = csv.reader(stream)
    if next(reader, None) != ["seed", "prng", "shifted_sobol"]:
        raise ValueError("Expected the CSV header from asian_samples")
    rows = []
    for i, row in enumerate(reader, 1):
        if i > 528 or len(row) != 3 or row[0] != str(i):
            raise ValueError("Expected consecutive seeds from 1 through 16 or 528")
        pair = (float(row[1]), float(row[2]))
        if not all(math.isfinite(value) and value >= 0 for value in pair):
            raise ValueError("Expected finite, nonnegative estimates")
        rows.append(pair)
    if len(rows) not in (16, 528):
        raise ValueError("Incomplete series from asian_samples")
    return rows


def _summary(values, low, high):
    avg = statistics.mean(values)
    sd = statistics.stdev(values)
    se = sd / math.sqrt(len(values))
    a, b = rmse_range(avg, sd, len(values), low, high)
    left, right = avg - 2 * se, avg + 2 * se
    if right < low or left > high:
        status = "misses"
    elif left <= low and right >= high:
        status = "contains"
    else:
        status = "partly overlaps"
    text = (
        f"  Mean {avg:.8f}   SE {se:.8f}\n"
        f"  Mean +/- 2 SE   {left:.8f} to {right:.8f} ({status} the price range)\n"
        f"  RMSE per run    {a:.8f} to {b:.8f}"
    )
    return text, status


def _compare(rows, low, high):
    for first, last in ((0, 16), (16, 528)):
        if last > len(rows):
            break
        print(f"\nSeeds {first+1} to {last}")
        for column, name in enumerate(("Pseudorandom", "Shifted Sobol")):
            values = [row[column] for row in rows[first:last]]
            text, _ = _summary(values, low, high)
            print(f"{name}\n{text}")
            if first:
                # Keep the 32 follow-up groups separate from the original run.
                states = [
                    _summary(values[i : i + 16], low, high)[1]
                    for i in range(0, len(values), 16)
                ]
                print(
                    f"  Groups of 16    {states.count('contains')} full, "
                    f"{states.count('partly overlaps')} partial, {states.count('misses')} disjoint"
                )


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    choice = ap.add_mutually_exclusive_group()
    choice.add_argument(
        "--fixings",
        type=int,
        choices=(12, 64),
        default=12,
        help="Number of closes in the average (default 12)",
    )
    choice.add_argument(
        "--native",
        action="store_true",
        help="Read 64-fixing prices from asian_samples on standard input",
    )
    ap.add_argument(
        "--resolution",
        type=int,
        choices=RESOLUTIONS,
        help="Grid divisions before the two extra cuts (default 1024, or 2048 with --native)",
    )
    args = ap.parse_args(argv)
    try:
        rows = _samples(sys.stdin) if args.native else None
        steps = 64 if rows else args.fixings
        resolution = args.resolution or (2048 if rows else 1024)
        if steps == 64:
            print(
                "Calculating the price range for 64 fixings...",
                file=sys.stderr,
                flush=True,
            )
        low, high = bounds(steps, resolution)
        print(
            f"Price for {steps} fixings at resolution {resolution:,}\n{low:.10f} to {high:.10f}"
        )
        if rows:
            _compare(rows, low, high)
    except (ArithmeticError, ValueError, csv.Error) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
