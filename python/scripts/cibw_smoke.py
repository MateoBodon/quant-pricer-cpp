#!/usr/bin/env python3
"""
Minimal runtime smoke test executed inside cibuildwheel.

Ensures the pyquant_pricer wheel imports and exercises Black–Scholes,
portfolio risk/stress, and Heston analytic helpers.
"""
from __future__ import annotations

import math

import numpy as np
import pyquant_pricer as qp


def main() -> None:
    call = qp.bs_call(100.0, 105.0, 0.02, 0.0, 0.25, 0.5)
    assert math.isclose(call, 5.376620585926435, rel_tol=0.0, abs_tol=1e-12)

    hparams = qp.HestonParams()
    hparams.kappa = 1.4
    hparams.theta = 0.04
    hparams.sigma = 0.5
    hparams.rho = -0.6
    hparams.v0 = 0.04

    market = qp.HestonMarket()
    market.spot = 100.0
    market.strike = 95.0
    market.rate = 0.01
    market.dividend = 0.0
    market.time = 0.75

    iv = qp.heston_implied_vol(market, hparams)
    assert 0.05 < iv < 1.0
    cf = qp.heston_characteristic_fn(0.5, market, hparams)
    assert isinstance(cf, complex)
    assert abs(cf) > 0.0
    scalar_price = qp.heston_call_analytic(market, hparams)
    markets = np.array([[100.0, 95.0, 0.01, 0.0, 0.75]])
    params = np.array([[1.4, 0.04, 0.5, -0.6, 0.04]])
    assert qp.heston_calls_analytic_batch(markets, params).tolist() == [scalar_price]
    assert qp.heston_implied_vols_batch(markets, params).tolist() == [iv]
    assert qp.heston_call_metrics_batch(markets, params).tolist() == [
        [scalar_price, iv]
    ]
    assert len(qp.heston_call_metrics_batch(markets, np.repeat(params, 2, axis=0))) == 2
    assert qp.heston_call_metrics_grid(markets, params).tolist() == [
        [[scalar_price, iv]]
    ]
    assert qp.heston_analytic_batch_policy() == {
        "max_process_workers": 4,
        "items_per_worker": 32,
    }
    assert (
        len(qp.heston_calls_analytic_batch(np.repeat(markets, 2, axis=0), params)) == 2
    )
    try:
        qp.heston_calls_analytic_batch(
            np.repeat(markets, 3, axis=0), np.repeat(params, 2, axis=0)
        )
    except ValueError as exc:
        assert "one row or match" in str(exc)
    else:
        raise AssertionError("mismatched Heston batch inputs must fail closed")

    positions = np.array(
        [
            [1.0, 2.0, 100.0, 105.0, 0.02, 0.01, 0.25, 0.5],
            [-1.0, -1.0, 100.0, 95.0, 0.02, 0.01, 0.30, 0.75],
        ],
        dtype=np.float64,
    )
    risk = qp.bs_portfolio_risk(positions)
    assert risk["position_metrics"].shape == (2, 7)
    assert risk["portfolio_totals"].shape == (6,)
    shocks = np.array([[0.0, 0.0, 0.0, 0.0, 0.0], [-0.1, 0.05, 0.01, 0.0, 1.0 / 365.0]])
    scenario = qp.bs_portfolio_scenarios(positions, shocks, detail=False)
    assert scenario["position_pnl"] is None
    assert scenario["portfolio_pnl"].shape == (2,)
    assert scenario["portfolio_pnl"][0] == 0.0

    # A large but finite strike can overflow when scaled before discounting.
    # Check both the exercised put and the unexercised call in the wheel.
    large_positions = np.array(
        [[sign, 1, 100, 1e308, 2, 0, 0, 3] for sign in (1, -1)], dtype=np.float64
    )
    large_risk = qp.bs_portfolio_risk(large_positions)
    pv = 1e308 * math.exp(-6)
    expected = np.array([[0] * 7, [pv - 100, pv - 100, -1, 0, 0, 2 * pv, -3 * pv]])
    np.testing.assert_allclose(
        large_risk["position_metrics"], expected, rtol=1e-14, atol=0
    )
    np.testing.assert_allclose(
        large_risk["portfolio_totals"], expected[1, 1:], rtol=1e-14, atol=0
    )


if __name__ == "__main__":
    main()
