"""Exercise decisions and conditional errors through the public Python binding."""

import math
import unittest

import pyquant_pricer as qp


def contract():
    option = qp.AmParams()
    option.type = qp.OptionType.Put
    option.spot, option.strike = 100, 125
    option.rate, option.dividend = math.log(1.25), 0
    option.vol, option.time = 0.01, 1
    p = qp.LsmcParams()
    p.base, p.num_paths, p.num_steps, p.seed = option, 16, 2, 17
    p.antithetic = False
    return p


class AmericanPolicyTest(unittest.TestCase):
    def test_unfinished_psor_exposes_diagnostics_and_rejects_price(self):
        p = qp.PsorParams()
        p.base.spot, p.base.strike, p.base.type = 100, 100, qp.OptionType.Call
        p.base.rate, p.base.dividend, p.base.vol, p.base.time = 0, 0, 0.2, 1
        p.grid.num_space, p.grid.num_time, p.grid.s_max_mult = 81, 50, 4
        p.log_space, p.upper_boundary = True, qp.UpperBoundary.Dirichlet
        p.stretch, p.omega = 0, 1.5
        p.max_iterations, p.tolerance = 1, 0.1
        capped = qp.american_psor(p)
        self.assertFalse(capped.converged)
        self.assertEqual(capped.total_iterations, p.grid.num_time)
        self.assertGreater(capped.unconverged_steps, 0)
        self.assertLess(capped.unconverged_steps, p.grid.num_time)
        self.assertTrue(math.isfinite(capped.max_residual))
        self.assertGreaterEqual(capped.max_residual, p.tolerance)
        self.assertTrue(math.isfinite(capped.last_iterate))
        with self.assertRaises(RuntimeError):
            _ = capped.price

        p.max_iterations, p.tolerance = 8000, 1e-8
        solved = qp.american_psor(p)
        self.assertTrue(solved.converged)
        self.assertEqual(solved.unconverged_steps, 0)
        self.assertLess(solved.max_residual, p.tolerance)
        self.assertTrue(math.isfinite(solved.price))
        self.assertEqual(solved.price, solved.last_iterate)

    def test_skipped_fit_does_not_skip_inception(self):
        r = qp.american_lsmc(contract())
        d = r.diagnostics
        self.assertTrue(d.exercise_now)
        self.assertFalse(d.deterministic)
        self.assertLess(d.training_continuation, 25)
        self.assertEqual((r.price, r.std_error), (25, 0))
        self.assertEqual(d.exercise_counts, [16, 0, 0])
        self.assertEqual(d.fit_used, [False])
        self.assertEqual(d.fit_status, ["too_few_itm"])
        self.assertEqual(d.condition_numbers, [None])
        self.assertTrue(math.isfinite(d.wait_value))
        self.assertTrue(math.isfinite(d.wait_std_error))

    def test_nested_dates_without_sampling(self):
        p = contract()
        p.base.vol, p.base.time, p.base.dividend = 0, 3, math.log(2)
        for n in (3, 6, 12):
            p.num_steps = n
            r = qp.american_lsmc(p)
            d = r.diagnostics
            self.assertTrue(d.deterministic)
            self.assertEqual((d.training_units, d.evaluation_units), (0, 0))
            self.assertEqual(d.fit_used, [])
            self.assertEqual(sum(d.exercise_counts), 1)
            self.assertEqual(d.exercise_counts[2 * n // 3], 1)
            self.assertAlmostEqual(r.price, 55)

    def test_paired_valuation_and_fit_controls(self):
        p = contract()
        p.base.strike, p.base.vol, p.base.rate = 100, 0.3, 0.05
        p.antithetic, p.num_paths, p.num_steps = True, 256, 4
        p.min_itm, p.ridge_lambda, p.itm_moneyness_eps = 32, 1e-8, 0.1
        r = qp.american_lsmc(p)
        d = r.diagnostics
        self.assertFalse(d.exercise_now)
        self.assertTrue(d.antithetic)
        self.assertEqual((d.training_units, d.evaluation_units), (256, 256))
        self.assertEqual(sum(d.exercise_counts), 512)
        self.assertEqual(d.fit_status, ["fitted"] * 3)
        self.assertTrue(all(n >= m for n, m in zip(d.regression_counts, d.itm_counts)))
        self.assertEqual((r.price, r.std_error), (d.wait_value, d.wait_std_error))
        self.assertGreater(r.std_error, 0)
        p.ridge_lambda = math.nan
        with self.assertRaises(ValueError):
            qp.american_lsmc(p)


if __name__ == "__main__":
    unittest.main()
