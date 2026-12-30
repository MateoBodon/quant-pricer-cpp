"""Compare the two barrier contracts through the public Python module."""

import math
import unittest

import pyquant_pricer as qp


def contract():
    p = qp.BarrierPdeParams()
    p.spot, p.strike = 100, 105
    p.rate, p.dividend, p.vol, p.time = 0.02, 0, 0.25, 1
    p.barrier.type, p.barrier.B = qp.BarrierType.UpIn, 120
    p.grid.num_space, p.grid.num_time, p.grid.s_max_mult = 201, 200, 4
    return p


def cash_on_first_hit(p, steps=4096):
    """Simpson integration of a unit rebate for an unhit upper barrier."""
    x = math.log(p.barrier.B / p.spot)
    drift = p.rate - p.dividend - 0.5 * p.vol**2
    dt = p.time / steps
    totals = [[], [], []]
    # At t = 0 the density and its derivatives vanish for x > 0.
    for i in range(1, steps + 1):
        t = dt * i
        variance = p.vol**2 * t
        gap = x - drift * t
        f = x * math.exp(-p.rate * t - gap**2 / (2 * variance))
        f /= t * math.sqrt(2 * math.pi * variance)
        # d(log f)/dx and the chain rule for x = log(B/S).
        slope = 1 / x - gap / variance
        delta = -f * slope / p.spot
        gamma = f * (slope**2 + slope - 1 / x**2 - 1 / variance) / p.spot**2
        weight = 1 if i == steps else 4 if i % 2 else 2
        for series, value in zip(totals, (f, delta, gamma)):
            series.append(weight * value)
    return tuple(math.fsum(series) * dt / 3 for series in totals)


class BarrierTest(unittest.TestCase):
    def test_pair(self):
        p, put = contract(), qp.OptionType.Put
        self.assertTrue(p.log_space and p.concentrate)
        self.assertEqual(p.barrier.rebate, 0)
        for focus in (True, False):
            p.concentrate = focus
            p.barrier.type = qp.BarrierType.UpIn
            active = qp.barrier_pde_greeks(p, put)
            self.assertEqual(active.price, qp.barrier_pde_price(p, put))
            self.assertAlmostEqual(active.delta, 0.0999730956, delta=0.00002)
            self.assertAlmostEqual(active.gamma, 0.0060690581, delta=0.000005)
            p.barrier.type = qp.BarrierType.UpOut
            cancelled = qp.barrier_pde_greeks(p, put)
            self.assertEqual(cancelled.price, qp.barrier_pde_price(p, put))
            self.assertLess(cancelled.delta, 0)
            market = (p.spot, p.strike, p.rate, p.dividend, p.vol, p.time)
            expected = qp.barrier_bs(put, p.barrier, *market)
            self.assertAlmostEqual(cancelled.price, expected, delta=0.001)
            self.assertAlmostEqual(active.price + cancelled.price, qp.bs_put(*market))
            self.assertAlmostEqual(
                active.delta + cancelled.delta, qp.bs_delta_put(*market)
            )
            self.assertAlmostEqual(active.gamma + cancelled.gamma, qp.bs_gamma(*market))

    def test_first_hit_discount_and_curvature(self):
        p = contract()
        p.barrier.type, p.barrier.B, p.barrier.rebate = qp.BarrierType.UpOut, 119.5, 1
        p.strike, p.rate, p.vol, p.time = 120, 0.05, 0.005, 3.56
        call = qp.OptionType.Call
        price, delta, gamma = cash_on_first_hit(p)
        market = (p.spot, p.strike, p.rate, p.dividend, p.vol, p.time)
        self.assertAlmostEqual(
            qp.barrier_bs(call, p.barrier, *market), price, delta=1e-10
        )
        self.assertLess(gamma, 0)
        p.grid.num_space, p.grid.num_time = 3201, 3200
        result = qp.barrier_pde_greeks(p, call)
        self.assertAlmostEqual(result.price, price, delta=0.0001)
        self.assertAlmostEqual(result.delta, delta, delta=0.00001)
        self.assertAlmostEqual(result.gamma, gamma, delta=0.0004)

        # With a nonzero yield the drift uses r - q, while the
        # discount to the time of first hit still uses r.
        p.dividend, p.vol, p.time = 0.025, 0.22, 1
        market = (p.spot, p.strike, p.rate, p.dividend, p.vol, p.time)
        price, delta, gamma = cash_on_first_hit(p)
        self.assertAlmostEqual(
            qp.barrier_bs(call, p.barrier, *market), price, delta=1e-10
        )
        p.grid.num_space, p.grid.num_time = 401, 400
        result = qp.barrier_pde_greeks(p, call)
        self.assertAlmostEqual(result.price, price, delta=0.0001)
        self.assertAlmostEqual(result.delta, delta, delta=0.00001)
        self.assertAlmostEqual(result.gamma, gamma, delta=0.00001)

    def test_hit_and_invalid_inputs(self):
        p, put = contract(), qp.OptionType.Put
        p.barrier.type, p.barrier.rebate = qp.BarrierType.UpOut, 3
        p.spot = p.barrier.B
        z = qp.barrier_pde_greeks(p, put)
        self.assertEqual((z.price, z.delta, z.gamma), (3, 0, 0))
        p.grid.num_space = 1
        with self.assertRaises(ValueError):
            qp.barrier_pde_price(p, put)
        p.grid.num_space = 201
        p.vol = float("nan")
        with self.assertRaises(ValueError):
            qp.barrier_pde_greeks(p, put)


if __name__ == "__main__":
    unittest.main()
