#!/usr/bin/env python3
"""Trace a portfolio loss to the short put in a three-position book.

Run from the source checkout with the installed Python extension.
The options share an underlying. All values are in model price units.
"""

from __future__ import annotations

import numpy as np
import pyquant_pricer as qp

# Type (1 call, -1 put), signed quantity, spot, strike, rate, yield, volatility, years.
positions = np.array(
    [
        [1, 120, 100, 95, 0.03, 0.01, 0.22, 90 / 365],
        [-1, -80, 100, 105, 0.03, 0.01, 0.25, 90 / 365],
        [1, 50, 100, 110, 0.03, 0.01, 0.28, 180 / 365],
    ],
    dtype=np.float64,
)

risk = qp.bs_portfolio_risk(positions)
print("Starting portfolio")
for name, value in zip(risk["total_columns"], risk["portfolio_totals"]):
    print(f"  {name:8} {value:12,.4f}")

# Spot return, additive volatility, rate and yield shifts, elapsed years.
shocks = np.array(
    [
        [0.00, 0.00, 0.000, 0.000, 0 / 365],
        [-0.10, 0.08, 0.010, 0.000, 1 / 365],
        [0.08, -0.03, -0.005, 0.002, 5 / 365],
    ],
    dtype=np.float64,
)

aggregate = qp.bs_portfolio_scenarios(positions, shocks, detail=False)
labels = ("Unchanged", "Spot down 10%", "Spot up 8%")
print("\nChange in portfolio value")
print("Volatility, rate and yield shifts are in percentage points.")
print("    Spot       Vol      Rate     Yield    Days     Change")
for shock, change in zip(shocks, aggregate["portfolio_pnl"]):
    spot, vol, rate, dividend, years = shock
    print(
        f"  {spot:6.0%} {100 * vol:9g} {100 * rate:9g} {100 * dividend:9g}"
        f" {365 * years:7g} {change:10,.2f}"
    )

# Request detail only when position attribution is needed. Its payload is
# scenario_count * position_count * 8 bytes.
detail = qp.bs_portfolio_scenarios(positions, shocks, detail=True)
print("\nChange by position")
for label, changes in zip(labels, detail["position_pnl"]):
    print(f"  {label}")
    for row, change in zip(positions, changes):
        side = "call" if row[0] == 1 else "put"
        print(f"    {row[1]:+4g} {side:4}  strike {row[3]:3g}  {change:10,.2f}")
