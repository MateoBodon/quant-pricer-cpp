# Price and hedge checks

The [native tests](../../../tests/test_barrier.cpp) cover both barrier
directions, calls and puts, rebates, zero time and deterministic paths.
The [command-line tests](../../../tests/test_cli_fast.py) compare the
scalar and bundled interfaces. The [Python tests](../../../tests/test_python_barrier_fast.py)
integrate the discounted first-hit density independently of the
analytic rebate calculation.

## Results on macOS

The FAST run passed 154 tests. The counter-based random number
generator’s cross-thread test skipped because OpenMP was off. After
the strike-equals-barrier change, the 20 affected native, command-line
and Python checks passed again. The installed wheel passed the barrier
tests, the wheel suite and the portfolio, exercise and zero-volatility
examples. The printed values in the API guide matched its Python code.

The [interactive example](../../images/barrier-put.html) uses 41 stock
prices from 90 to 130. Each price was checked against both analytic
barrier values. For both legs the 801-node solver agreed with the
reflection calculation within 0.001 for price and 0.0001 for each
derivative. The static figure uses the limiting slope just below
120 for its open endpoint. At 120 the solver reports the derivative
after activation.

## Where a finer grid matters

An 801-node grid still gets the sign of gamma wrong in the
[low-volatility rebate case](../../Validation.md#barrier-rebates-and-grid-resolution).
At 6,401 nodes the error falls below 0.00007. The example keeps
the domain fixed. Enlarging the domain tests a different error.

A separate call pays only between 109.99 and 110. Its price is
about 1.11 × 10⁻¹³. The test checks a positive value against the
integral over that short interval. An ordinary absolute tolerance
of one cent would accept zero.
