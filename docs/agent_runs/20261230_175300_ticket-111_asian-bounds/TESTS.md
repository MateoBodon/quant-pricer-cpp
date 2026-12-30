# Checks on the average-price calculation

The one-date calculation agreed with Black–Scholes to within
10⁻¹². For two dates, direct integration over the first return
gave a price between the bounds. A separate check tracked the
probability and excess first moment in the last, unbounded bin.

The C++ example reproduced the original benchmark means and
standard errors to within 2 × 10⁻¹⁴. The check used prices from
the benchmark counters. Host clock warnings preclude a timing
comparison here.

The [report test](../../../tests/test_qmc_fast.py) recalculates
the root mean square error from individual runs.
It checks the two endpoints and the case where the nearest possible
price lies inside the interval. It also rejects mismatched contracts,
missing rows and invalid seeds.

## Local build

Of 155 fast tests, 153 passed on the first run. The OpenMP
thread check skipped because this build disabled OpenMP.
The metrics snapshot failed because an environment override
redirected the manifest. Restoring the default path cleared
that failure without a change to the test or the snapshot.
The pricing report test passed again after a change to handle
Windows path separators in its manifest check.

A fresh Python 3.12 environment built the package from the
README's sparse source selection with the pinned submodules.
The portfolio, zero-volatility, barrier and early-exercise
examples all ran against the installed extension.

The rendered guide and chart were checked at widths of 320,
390 and 1,366 pixels. Repeating the chart command reproduced
the estimates and error bounds for all 24 combinations of
payoff, method and path count. Elapsed times vary by run.
