#!/usr/bin/env python3
"""Compare two barrier puts with one vanilla put, keeping the barrier fixed.

After installing this checkout, run python -IB python/examples/barrier_put.py.
Use --check to verify both charts, --figure to print the delta chart as SVG
or --table to print a fresh copy of the interactive guide's model inputs.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pyquant_pricer as qp

K, B, RATE, VOL = 105, 120, 0.02, 0.25
PUT = qp.OptionType.Put


def terms(spot):
    return spot, K, RATE, 0, VOL, 1


def put(spot):
    args = terms(spot)
    return qp.bs_put(*args), qp.bs_delta_put(*args), qp.bs_gamma(*args)


def knock_in(spot):
    """Reflection formula before activation, ordinary put after a hit."""
    return put(spot) if spot >= B else reflected_put(spot)


def reflected_put(spot):
    """Apply the pre-hit formula, including its one-sided limit at B."""
    m = 2 * RATE / VOL**2 - 1
    reflected = B**2 / spot
    weight = (B / spot) ** m
    price, delta, gamma = put(reflected)
    return (
        weight * price,
        -weight * (m * price + reflected * delta) / spot,
        weight
        * (m * (m + 1) * price + 2 * (m + 1) * reflected * delta + reflected**2 * gamma)
        / spot**2,
    )


def pair(spot):
    plain = put(spot)
    inside = knock_in(spot)
    outside = tuple(v - i for v, i in zip(plain, inside))
    return inside, outside, plain


def grid(nodes, spot=100):
    p = qp.BarrierPdeParams()
    p.spot, p.strike, p.rate, p.dividend, p.vol, p.time = terms(spot)
    p.barrier.B, p.barrier.rebate = B, 0
    p.grid.num_space, p.grid.num_time, p.grid.s_max_mult = nodes, nodes - 1, 4
    for kind in (qp.BarrierType.UpIn, qp.BarrierType.UpOut):
        p.barrier.type = kind
        z = qp.barrier_pde_greeks(p, PUT)
        if z.price != qp.barrier_pde_price(p, PUT):
            raise ArithmeticError(f"Scalar price differs at {spot} with {nodes} nodes")
        yield z.price, z.delta, z.gamma


def table():
    # Each row is [spot, in price, in delta, out price, out delta].
    # The rows are separate valuations with no earlier hit.
    rows = []
    for spot in range(90, 131):
        inside, outside, _ = pair(spot)
        barrier = qp.BarrierSpec()
        barrier.B = B
        for kind, expected in zip(
            (qp.BarrierType.UpIn, qp.BarrierType.UpOut), (inside, outside)
        ):
            barrier.type = kind
            price = qp.barrier_bs(PUT, barrier, *terms(spot))
            if not math.isclose(price, expected[0], abs_tol=1e-11, rel_tol=0):
                raise ArithmeticError(f"Price mismatch for {kind} at {spot}")
        rows.append([spot, *(round(x, 12) for x in (*inside[:2], *outside[:2]))])
    return rows


def delta_figure():
    """Plot both histories. The open point is the limit just below the barrier."""
    ink, green, blue = "#153938", "#006550", "#345087"
    paper, muted = "#f6faf8", "#436060"
    start = 90
    at = 100

    def x(s):
        return 68 + 12 * (s - start)

    def y(d):
        return 116 - d * 210

    def dot(s, d, color, *, hollow=False):
        fill, stroke = (paper, color) if hollow else (color, paper)
        return (
            f'<circle cx="{x(s)}" cy="{y(d):.2f}" r="5.3" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
        )

    def curve(fn, color):
        return (
            f'<polyline fill="none" stroke="{color}" stroke-width="3.4" '
            'stroke-linejoin="round" points="'
            + " ".join(f"{x(s)},{y(fn(s)[1]):.2f}" for s in range(start, B + 1))
            + '"/>'
        )

    def label(a, b, text, color=muted, anchor="start", bold=False, size=17):
        return (
            f'<text x="{a}" y="{b}" text-anchor="{anchor}" fill="{color}" '
            f'font-weight="{650 if bold else 440}" font-size="{size}">{text}</text>'
        )

    before, after = reflected_put(at)[1], put(at)[1]
    items = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 462 315" '
        'width="640" height="436" role="img" aria-labelledby="title desc">',
        '<title id="title">Delta of an up-and-in put before and after activation</title>',
        '<desc id="desc">At a stock price of 100, delta is '
        f"{before:+.3f} before a hit and {after:.3f} after one. "
        "At 120 the put activates. The open circle shows the limit from below.</desc>",
        f'<rect width="462" height="315" rx="9" fill="{paper}"/>',
        '<g font-family="system-ui, sans-serif">',
        label(18, 31, "Knock-in put delta", ink, bold=True, size=21),
        label(437, 31, f"Barrier {B}", anchor="end"),
    ]
    for d in (0.25, 0, -0.25, -0.5):
        val = f"{d:.2f}".replace("-", "−") if d else "0"
        line = "#91a7a4" if d == 0 else "#d4e2de"
        items += [
            f'<path d="M68 {y(d)}H428" stroke="{line}"/>',
            label(58, y(d) + 6, val, anchor="end", size=16),
        ]
    for s in range(start, B + 1, 10):
        if s in (at, B):
            items.append(
                f'<path d="M{x(s)} 47V263" stroke="#889f9b" stroke-dasharray="3 4"/>'
            )
        items.append(label(x(s), 282, str(s), ink, "middle", bold=s == at))
    items += [
        label(248, 306, "Stock price", anchor="middle"),
        curve(reflected_put, green),
        curve(put, blue),
        dot(at, before, green),
        dot(at, after, blue),
        dot(B, reflected_put(B)[1], green, hollow=True),
        dot(B, put(B)[1], blue),
        label(174, 81, f"{before:+.3f}", green, "end", True, 19),
        label(200, 55, "Before the first hit", green, bold=True),
        label(202, 240, f"{after:+.3f}".replace("-", "−"), blue, bold=True, size=19),
        label(284, 240, "After a hit", blue, bold=True),
        "</g>",
        "</svg>",
    ]
    return "\n".join(items)


def check():
    chart = Path(__file__).resolve().parents[2] / "docs/images/barrier-put.html"
    marker = '<script type="application/json" id="prices">'
    content = chart.read_text(encoding="utf-8")
    if content.count(marker) != 1:
        raise ValueError("Cannot find the model table")
    saved = json.loads(content.split(marker)[1].split("</script>")[0])
    expected = table()
    if len(expected) != len(saved):
        raise ValueError("The chart has the wrong number of rows")
    for row, actual in zip(expected, saved):
        if len(actual) != len(row) or any(
            not math.isclose(x, y, abs_tol=2e-12, rel_tol=0)
            for x, y in zip(row, actual)
        ):
            raise ValueError(f"Stale chart row for spot {row[0]}")
        spot = row[0]
        for ref, computed in zip(pair(spot), grid(801, spot)):
            for x, y, tolerance in zip(ref, computed, (0.001, 0.0001, 0.0001)):
                if not math.isclose(x, y, abs_tol=tolerance, rel_tol=0):
                    raise ArithmeticError(f"Grid differs at spot {spot}: {x} vs {y}")
    svg = chart.with_name("barrier-delta.svg")
    if svg.read_text(encoding="utf-8").strip() != delta_figure():
        raise ValueError("The delta chart differs from the reflection formula")
    print("Both contracts agree with the charts and the 801-node grid.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument(
        "--table", action="store_true", help="Print chart values as JSON"
    )
    options.add_argument(
        "--check", action="store_true", help="Check both prices and Greeks"
    )
    options.add_argument(
        "--figure", action="store_true", help="Print the delta chart as SVG"
    )
    args = parser.parse_args()
    if args.table:
        print(json.dumps(table(), allow_nan=False))
    elif args.figure:
        print(delta_figure())
    elif args.check:
        check()
    else:
        print("Spot 100, strike 105, upper barrier 120, no rebate")
        print(
            f"{'Method':<12}  {'Contract':<10} {'Price':>12} {'Delta':>12} {'Gamma':>12}"
        )
        for name, rows in [
            ("Reflection", pair(100)),
            ("201 nodes", grid(201)),
            ("801 nodes", grid(801)),
            ("1,601 nodes", grid(1601)),
        ]:
            for label, (price, delta, gamma) in zip(
                ("Knock-in", "Knock-out", "Vanilla"), rows
            ):
                print(
                    f"{name:<12}  {label:<10} {price:12.8f} {delta:12.8f} {gamma:12.8f}"
                )


if __name__ == "__main__":
    main()
