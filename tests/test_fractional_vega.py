"""Check signed position vega at fractional maturities. Synthetic inputs only.

Run with the installed Python extension and NumPy. OpenAI Codex wrote these
checks. The rounding error is injected only in the negative control.
"""
import math
import random
import unittest

import numpy as np
import pyquant_pricer as qp


BUMP = 1e-5
SEED = 12898886250142636648
COLUMNS = ("price", "value", "delta", "gamma", "vega", "theta", "rho")


def panel():
    """Return 48 groups, each with two calls and two puts sharing a forward."""
    rng = random.Random(SEED)
    rows = []
    for days in (1, 2, 6, 30, 180, 365):
        for eighth in (1, 3, 5, 7):
            t = (days + eighth / 8) / 365
            for _ in range(2):
                s = rng.uniform(60, 180)
                r = rng.uniform(-0.025, 0.08)
                q = rng.uniform(-0.015, 0.05)
                v = rng.uniform(0.10, 0.60)
                u = rng.uniform(-1.25, 1.25)
                n = rng.choice((-4.5, -1.25, 0.75, 3.5))
                k = s * math.exp((r - q) * t - u * v * math.sqrt(t))
                for carry in (0, 0.037):
                    for side in (1, -1):
                        spot = s * math.exp(carry * t)
                        rows.append([side, n, spot, k, r, q + carry, v, t])
    return np.array(rows, dtype=np.float64)


def metrics(rows, shift=0.0):
    x = rows.copy()
    x[:, 6] += shift
    result = qp.bs_portfolio_risk(x)
    if tuple(result["position_columns"]) != COLUMNS:
        raise AssertionError("Unexpected risk columns")
    values = result["position_metrics"]
    if values.shape != (len(rows), len(COLUMNS)) or not np.isfinite(values).all():
        raise AssertionError("Invalid position metrics")
    return values


def sensitivity(rows):
    """Use signed position value on both sides of the volatility bump."""
    return (metrics(rows, BUMP)[:, 1] - metrics(rows, -BUMP)[:, 1]) / (2 * BUMP)


def analytic_vega(rows):
    """Black-Scholes vega per unit change in annualized volatility."""
    out = []
    for _, n, s, k, r, q, v, t in rows:
        root = math.sqrt(t)
        d1 = (math.log(s / k) + (r - q + 0.5 * v * v) * t) / (v * root)
        density = math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi)
        out.append(n * s * math.exp(-q * t) * density * root)
    return np.array(out)


class FractionalVega(unittest.TestCase):
    def test_vega_per_unit_volatility(self):
        rows = panel()
        self.assertEqual(rows.shape, (192, 8))
        self.assertTrue(np.any(rows[:, 1] < 0) and np.any(rows[:, 1] > 0))
        reported = metrics(rows)[:, 4]
        np.testing.assert_allclose(
            reported, analytic_vega(rows), rtol=1e-10, atol=1e-10, equal_nan=False
        )
        np.testing.assert_allclose(
            reported, sensitivity(rows), rtol=2e-6, atol=2e-6, equal_nan=False
        )

    def test_rounding_only_vega_is_detectable(self):
        rows = panel()
        rounded = rows.copy()
        rounded[:, 7] = np.rint(365 * rounded[:, 7]) / 365

        def service(x):
            rounded_input = x.copy()
            rounded_input[:, 7] = np.rint(365 * x[:, 7]) / 365
            answer = metrics(x).copy()
            answer[:, 4] = metrics(rounded_input)[:, 4]
            return answer

        truth = metrics(rows)
        adapter = service(rows)
        np.testing.assert_array_equal(adapter[:, :2], truth[:, :2])
        # A whole-day panel cannot expose this adapter.
        np.testing.assert_array_equal(service(rounded), metrics(rounded))
        miss = ~np.isclose(adapter[:, 4], sensitivity(rows), rtol=2e-6, atol=2e-6)
        self.assertEqual(int(miss.reshape(-1, 4).any(axis=1).sum()), 48)


if __name__ == "__main__":
    unittest.main()
