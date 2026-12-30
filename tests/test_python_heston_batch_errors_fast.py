#!/usr/bin/env python3
"""A rejected Heston quote must raise on the caller and leave the batch API usable."""

import subprocess
import sys
import unittest


def exercise_batches() -> None:
    import numpy as np
    import pyquant_pricer as qp

    policy = qp.heston_analytic_batch_policy()
    chunk = policy["items_per_worker"]
    params = np.array([[1.5, 0.04, 0.5, -0.5, 0.04]])
    for price in (
        qp.heston_calls_analytic_batch,
        qp.heston_puts_analytic_batch,
        qp.heston_implied_vols_batch,
        qp.heston_call_metrics_batch,
        qp.heston_call_metrics_grid,
    ):
        # Two parameter rows make the grid genuinely Cartesian. The other
        # entry points broadcast one parameter row over all markets.
        grid = price is qp.heston_call_metrics_grid
        rows = np.repeat(params, 2 if grid else 1, axis=0)
        for count in (4, 2 * chunk):
            markets = np.tile([100.0, 100.0, 0.0, 0.0, 1.0], (count, 1))
            valid = price(markets, rows)
            # A finite rate passes input validation. Discounting the strike
            # underflows inside the solver after earlier rows have succeeded.
            bad = markets.copy()
            bad[-1, 2] = 1000.0
            with np.testing.assert_raises_regex(ValueError, "Discounted strike"):
                price(bad, rows)

            # The earlier failure is at the end of one range. The later
            # failure can finish first at the start of the next range.
            bad = markets.copy()
            bad[count // 2 - 1, 3] = 1000.0
            bad[count // 2, 2] = 1000.0
            with np.testing.assert_raises_regex(ValueError, "Discounted spot"):
                price(bad, rows)
            np.testing.assert_array_equal(price(markets, rows), valid)


class HestonBatchErrors(unittest.TestCase):
    def test_worker_exceptions_and_recovery(self) -> None:
        # Contain a native abort and bound the wait if a failed batch leaks slots.
        result = subprocess.run(
            [sys.executable, __file__, "--exercise"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    if sys.argv[1:] == ["--exercise"]:
        exercise_batches()
    else:
        unittest.main(verbosity=2)
