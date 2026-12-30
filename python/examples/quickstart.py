#!/usr/bin/env python3
"""Price single options, a Heston batch and a portfolio through pyquant_pricer.

Run with python -IB python/examples/quickstart.py after installing the
extension. The examples use fixed parameters and write no reports.
With a full checkout and developer dependencies, --diagnose-calibration
compares two integration methods for a one-year Heston call.
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pyquant_pricer as qp


def price_vanilla() -> None:
    spot = 100.0
    strike = 105.0
    rate = 0.02
    dividend = 0.01
    vol = 0.25
    expiry = 0.5
    call = qp.bs_call(spot, strike, rate, dividend, vol, expiry)
    delta = qp.bs_delta_call(spot, strike, rate, dividend, vol, expiry)
    print(f"Black–Scholes call: {call:.4f} (delta {delta:.4f})")


def price_barrier() -> None:
    barrier = qp.BarrierSpec()
    barrier.type = qp.BarrierType.DownOut
    barrier.B = 95.0
    barrier.rebate = 0.0
    spot = 100.0
    strike = 100.0
    rate = 0.03
    dividend = 0.0
    vol = 0.2
    expiry = 1.0
    price = qp.barrier_bs(
        qp.OptionType.Call, barrier, spot, strike, rate, dividend, vol, expiry
    )
    print(f"Down-and-out call (Reiner–Rubinstein): {price:.4f}")


def heston_helpers() -> None:
    params = qp.HestonParams()
    params.kappa = 1.5
    params.theta = 0.04
    params.sigma = 0.5
    params.rho = -0.5
    params.v0 = 0.04

    market = qp.HestonMarket()
    market.spot = 100.0
    market.strike = 100.0
    market.rate = 0.01
    market.dividend = 0.0
    market.time = 1.0

    iv = qp.heston_implied_vol(market, params)
    phi = qp.heston_characteristic_fn(1.0, market, params)
    print(
        f"Heston call implied volatility {iv:.4%}, "
        f"characteristic function at 1 = {phi.real:.4f}{phi.imag:+.4f}i"
    )


def price_heston_batch() -> None:
    """Price three contracts with one set of Heston parameters."""
    markets = np.array(
        [
            [100.0, 90.0, 0.015, 0.005, 0.5],
            [100.0, 100.0, 0.015, 0.005, 1.0],
            [100.0, 110.0, 0.015, 0.005, 2.0],
        ],
        dtype=np.float64,
    )
    params = np.array([[1.5, 0.04, 0.6, -0.45, 0.04]])
    metrics = qp.heston_call_metrics_batch(markets, params)
    print("Heston analytic batch:")
    print("  Strike   Years       Call    Implied volatility")
    for market, (price, volatility) in zip(markets, metrics):
        print(f"  {market[1]:6g} {market[4]:7g} {price:10.4f} {volatility:21.2%}")


def portfolio_risk_and_stress() -> None:
    """Reprice two long calls and a short put under a joint shock."""
    positions = np.array(
        [
            [1, 120, 100, 95, 0.03, 0.01, 0.22, 90 / 365],
            [-1, -80, 100, 105, 0.03, 0.01, 0.25, 90 / 365],
            [1, 50, 100, 110, 0.03, 0.01, 0.28, 180 / 365],
        ],
        dtype=np.float64,
    )
    risk = qp.bs_portfolio_risk(positions)
    totals = dict(zip(risk["total_columns"], risk["portfolio_totals"]))
    shocks = np.array(
        [[0, 0, 0, 0, 0], [-0.10, 0.08, 0.01, 0, 1 / 365]],
        dtype=np.float64,
    )
    pnl = qp.bs_portfolio_scenarios(positions, shocks, detail=False)["portfolio_pnl"]
    print("Starting portfolio")
    for name, value in totals.items():
        print(f"  {name:8} {value:12,.4f}")
    print(f"Change with no shock {pnl[0]:,.2f}")
    print(
        "After one day, spot down 10%, volatility up 8 percentage points "
        f"and rates up 1 percentage point, the change is {pnl[1]:,.2f}."
    )


def maybe_run_heston(repo_root: Path) -> None:
    """Check both pricing routines without reading a surface or fitting a model."""
    optional_modules = ("matplotlib", "pandas", "scipy")
    missing = [
        name for name in optional_modules if importlib.util.find_spec(name) is None
    ]
    if missing:
        print(
            "Missing optional packages "
            f"({', '.join(missing)}), skipping the comparison."
        )
        return
    scripts = repo_root / "scripts"
    if not (scripts / "calibrate_heston.py").is_file():
        print("A full source checkout is required for the calibration diagnostic.")
        return

    sys.path.insert(0, str(scripts))
    try:
        from calibrate_heston import heston_call_price
    finally:
        sys.path.pop(0)

    values = (1.5, 0.04, 0.5, -0.5, 0.04)
    price = heston_call_price(100, 100, 0.01, 0, 1, values)
    market = qp.HestonMarket()
    market.spot, market.strike = 100, 100
    market.rate, market.dividend, market.time = 0.01, 0, 1
    params = qp.HestonParams()
    params.kappa, params.theta, params.sigma, params.rho, params.v0 = values
    native = qp.heston_call_analytic(market, params)
    # QuantLib 1.42.1, adaptive integration, flat curves, 360 days on Actual/360.
    reference = 7.688416300139927
    print("One-year Heston call at spot and strike 100")
    print(
        f"  C++ {native:.10f}    Python {price:.10f}    QuantLib reference {reference:.10f}"
    )
    if not all(abs(x - reference) < 1e-8 for x in (price, native)):
        raise ArithmeticError(
            "Rebuild the extension and check the two integration methods."
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Price options and reprice a portfolio."
    )
    parser.add_argument(
        "--diagnose-calibration",
        action="store_true",
        help="Compare a Heston price from the library with the standalone calibration script.",
    )
    args = parser.parse_args()
    price_vanilla()
    price_barrier()
    heston_helpers()
    price_heston_batch()
    portfolio_risk_and_stress()
    if args.diagnose_calibration:
        maybe_run_heston(Path(__file__).resolve().parents[2])


if __name__ == "__main__":
    main()
