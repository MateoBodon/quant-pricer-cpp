# Portfolio risk and scenario analysis

<a name="european-portfolio-risk-and-stress"></a>

A short put can account for most of a loss even when the largest
position is a long call. A put becomes more valuable as the underlying
falls. A seller who owes that payoff loses money. A rise in volatility
can make the same put more expensive again.

The [portfolio example](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/python/examples/portfolio_risk.py)
holds European options on one underlying. The model starts at spot 100
with a 3% rate and 1% dividend yield. Suppose spot falls 10%, volatility
rises eight percentage points, rates rise one percentage point and one
day passes. The yield stays fixed.

| Position | Change in value |
| --- | ---: |
| Long 120 calls, strike 95 | −474.42 |
| Short 80 puts, strike 105 | −654.37 |
| Long 50 calls, strike 110 | −57.56 |
| **Book** | **−1,186.35** |

The book starts at 515.25 in model price units. It can lose more than
that because the short put is a liability. The final value is −671.11.
The library sums the unrounded changes before display.

## API contract

After [installing the Python extension](../../README.md), run this
example to recover the unrounded changes in the table.

```python
import numpy as np
import pyquant_pricer as qp

# Type, quantity, spot, strike, rate, yield, volatility, years
book = np.array([
    [1, 120, 100, 95, .03, .01, .22, 90 / 365],
    [-1, -80, 100, 105, .03, .01, .25, 90 / 365],
    [1, 50, 100, 110, .03, .01, .28, 180 / 365],
], dtype=np.float64)

# Spot return, volatility, rate and yield shifts, elapsed years
shock = np.array([[-.10, .08, .01, 0, 1 / 365]])
result = qp.bs_portfolio_scenarios(book, shock, detail=True)
print(result["position_pnl"][0])
print(result["portfolio_pnl"][0])
```

**Positions.** Use one row per position, with 1 for a call and −1 for
a put. Put the sign of the holding in the quantity column. Include any
contract multiplier there. Rates and yields compound continuously.
Enter annual volatility as a decimal. Keep the time to expiry in
years, including [fractions of a day](FRACTIONAL_VEGA.md).

**Shocks.** Each row describes a change from the original book. A spot
return of −0.10 multiplies every spot by 0.90. The next three shifts
add to volatility, rate and yield. The last entry reduces the remaining
time, with a floor of zero. Once a position reaches expiry the model
pays intrinsic value at the shocked spot. It does not simulate the path
to that date or assign a probability to the shock.

**Results.** `base_portfolio_value` gives the starting value.
`portfolio_pnl` has one entry per shock. The current source subtracts
the starting premium from the new one, then multiplies the change
by the signed quantity. This keeps the change exactly zero when
the price stays fixed. The optional `position_pnl`
matrix has a row for each shock and a column for each position.
With `detail=False`, the default, that field is `None`. For 20,000
positions and 16 shocks the totals occupy 128 bytes. Position detail
adds 2,560,000 bytes of array storage.

**Local risk.** `bs_portfolio_risk(book)` returns `position_metrics`
and `portfolio_totals`. Read their names from `position_columns` and
`total_columns`. Only price is per option. Value, delta, gamma, vega,
calendar theta and rho already include the signed quantity.

For the book above, delta is 153.01 per unit of spot. A fall of ten
units suggests a loss of about 1,530 from delta alone. To isolate
curvature, set the last four entries of the shock to zero. Repricing
the spot move alone gives a loss of **1,381.96**. The rest of the
difference from the table reflects the other changes acting together.

- Interpret a total delta only after grouping positions by underlying.
- Multiply vega or rho by 0.01 for a first-order change of one percentage
  point in volatility or rates. Calendar theta is per elapsed year.
- The [v0.4.0 release](https://github.com/MateoBodon/quant-pricer-cpp/releases/tag/v0.4.0)
  can report incorrect [Greeks at zero volatility](DETERMINISTIC_GREEKS.md).
  Use the corrected source for that case.

**C++.** In `quant::portfolio`, pass a vector of `VanillaPosition`
objects to `price_risk`. For `scenario_pnl`, add a vector of `MarketShock`
objects and pass `true` to request position detail. The flat vector
stores all positions for the first shock, then all positions for the
next one. Without detail the vector is empty.

The [implementation](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/src/portfolio.cpp)
rejects empty inputs, invalid types, nonfinite values, nonpositive
spots or strikes, negative times or volatilities, spot returns at or
below −100% and negative shocked volatility. Even finite inputs can
overflow during the calculation.

## What the benchmark measured

The [July 2026 benchmark](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/scripts/benchmark_portfolio_risk.py)
compared one Python call into the batch API with a Python loop over
the scalar C++ functions. The inputs were generated by fixed formulas.
The [recorded build](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/artifacts/portfolio_risk_release_v040.json)
used the wheel from `60c4e9da` on an Apple M3 Pro with Apple clang 21,
Python 3.12.2 and NumPy 2.5.0.

**Scenario totals.** For 20,000 positions and 16 shocks, both methods
returned aggregate P&L. The largest absolute difference was `4.37e-11`
price units. The batch processed 32.13 million position and shock
combinations per second. Neither method returned position detail.
The [timing chart](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/images/portfolio-risk-v040.svg)
compares the two ways of calling the same pricing functions.

**Risk on 100,000 calls.** The batch processed 20.25 million positions
per second. It shared discount factors and normal distribution terms
across price and five Greeks. The loop made four calls per option for
price, delta, gamma and vega and combined the results in one accumulator.
The batch also returned theta, rho, individual rows and separate totals.
The workloads differ, so their ratio cannot isolate the cost of pricing.

Each entry below gives the median time in milliseconds across seven
runs after one warm-up, followed by the observed range.

| Method | Median and range (ms) |
| --- | ---: |
| Scenarios, batch | 9.96 (9.93–10.07) |
| Scenarios, loop | 278.08 (275.63–288.28) |
| Risk, batch | 4.94 (4.55–5.00) |
| Risk, loop | 99.63 (98.32–103.25) |

The [seven measurements](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/artifacts/portfolio_risk_benchmark_v1.json)
per method describe that release and machine. They give little information
about tail latency or the speed of another vectorized implementation.
Peak memory for the process was 121,831,424 bytes, including more than
the returned arrays.

## Numerical checks

The [QuantLib comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/tests/test_python_portfolio_risk_fast.py)
covered 60 positions with positive volatility and 72 combinations of a
position and a shock. The [largest absolute differences](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/artifacts/portfolio_risk_quantlib_parity_v1.json)
were `3.91e-14` for price, `3.40e-12` for a Greek (theta), `2.06e-13`
for position P&L and `2.66e-13` for portfolio P&L.

The code returns zero directly for a zero shock. To check repricing,
use a nonzero shock too. All 32 concurrent replays agreed numerically.
The report calls them `bitwise_identical`, but the test used NumPy array
equality, which treats positive and negative zero as equal.

Two locked SSVI hedge checks failed during the original evaluation.
The [later tests](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/TESTS.md)
of portfolio arithmetic cannot settle those separate failures.
See the [historical results](../Results.md) for the release record.
