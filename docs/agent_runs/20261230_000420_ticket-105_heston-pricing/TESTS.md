# Numerical checks and limitations

The [commands](COMMANDS.md) identify the build and the inputs.
The [formula notes](../../Heston.md) cover the inversion, the
variance draws and the backward second-moment check.

## Prices and strikes

The first comparison uses four models, seven maturities and 31
strikes. The second uses three other models, seven other maturities
and 13 strikes. Its inputs were fixed before running that grid. Both
use spot 100 and Actual/365 Fixed.

- For each call and put, compare adaptive integration and exponential
  fitting in QuantLib 1.42.1. If either calculation fails or the
  prices differ by more than 10⁻⁷ price units, use a cosine expansion
  as a third method. Two prices in the first grid needed this check.
  The script fails when no two references agree.
- Require a price within 10⁻⁷ of the selected reference. Test the
  discounted price bounds, strike monotonicity, slope bounds,
  convexity and put–call parity at tolerance 10⁻⁸. The installed
  wheel passed both grids with no unresolved references, refusals
  or shape violations.
- The Python binding test used to expect 9.576102069082546 for a
  270-day call on Actual/360. Adaptive integration, exponential
  fitting and the cosine expansion agreed on 9.576101984455.
  The test retains twelve decimal places for the price and the
  implied volatility.
- At perfect correlation, set spot and maturity to one, rates and
  long-run variance to zero, and take κ = 0.2, σ = 0.4, v₀ = 0.04.
  Then log stock equals the change in variance divided by σ.
  Expanding the discriminant reduced the absolute error in the
  characteristic function at frequency 10⁶ from about 10⁻⁶ to
  below 10⁻¹¹ against the square-root variance transform.

The endpoint case is a check on arithmetic. Some oscillatory
integrals still reach the work limit. The solver rejects an
unresolved result. A price close to its discounted bound may also
fail to identify an implied volatility.

## Sensitivity of the simulation reference

For the three simulated calls, the C++ integral and adaptive
QuantLib prices differed by less than 10⁻¹². Other methods require
care. In the six-month case, exponential fitting differed from
adaptive integration by 8.96 × 10⁻⁶. The cosine expansion with
width 20 differed by −4.47 × 10⁻⁵ even with 65,536 terms.

Holding 4,096 terms fixed and increasing the width to 40 reduced
the absolute difference below 10⁻⁹. Widening it to 160 increased
the difference to 6.50 × 10⁻⁷. At that width, 16,384 terms reduced
it below 10⁻¹². The [full width check](COMMANDS.md#check-the-six-month-reference)
retains the less accurate combinations.

## Variance, paths and sampling error

The [native tests](../../../tests/test_heston.cpp) include positive
variance draws from the exponential branch, a grid that reaches a
second-moment pole after two steps and the deterministic variance
limit. The [two-step calculation](../../Heston.md#the-second-moment-over-several-steps)
explains why a single-step test misses the pole.

The repeated comparison uses counter-based draws with 8,192
antithetic pairs, seeds 2025 through 2040 and grids of 8, 16, 32,
64 and 128 steps. The 480 estimates from the two original methods
remained unchanged after the addition of full truncation. A separate
Euler loop using the same random draws agreed with the two Euler
implementations within 2 × 10⁻¹⁵ price units. A shared random
generator cannot test the generator itself.

One seed gives a signed error and a sampling error estimate.
The repeated comparison uses the variation of the signed errors
across seeds to estimate the standard error of their mean. RMSE
uses the mean of the squared errors without an extra variance
term. All 720 prices admitted an implied volatility. An unavailable
volatility would leave a row in the price comparison.

## Batch failures and calibration

- The [installed batch test](../../../tests/test_python_heston_batch_errors_fast.py)
  places an invalid discounted amount in a later row. The caller
  receives the exception after workers join. A second case checks
  the first error in output order. A subsequent valid call succeeds.
- The [calibration tests](../../../tests/test_heston_numerics_fast.py)
  use independently priced calls and puts at four maturities. They
  cover selection of strikes before option sides, spread weights,
  failed restarts, convergence, bounds, fitted values and a change
  of date before saving. The parameters fit the same contracts
  used to estimate them.
- The [rolling report tests](../../../tests/test_var_report_fast.py)
  cover the forecast window and loss presentation. No historical
  option inputs were used to generate a new result.
