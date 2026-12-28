# Checking a price, a hedge and an exercise rule

A price can match its reference while delta misses a change in value.
A solver can meet its tolerance while the price is off by 31%. The
checks below compare each quantity with its own reference.

## Reproduce the checks

Use the [source revision and installation commands](../README.md).
From the same activated environment, run

```bash
python -IB tests/test_zero_volatility_fast.py
python -IB tests/test_fractional_vega.py -v
python -IB tests/test_python_american_fast.py -v
python -IB python/examples/check_american_exercise.py
```

The first check compares the reported Greeks with changes in discounted
cash flows. The second tests fractional maturities. The last two check
exercise decisions, sampling errors and solver diagnostics.

## What would expose a wrong hedge?

At zero volatility the terminal stock price is the forward. Move spot
without crossing the exercise boundary. The option price is linear
on each side, so its change must equal delta times the spot change.
At the boundary, a two-sided slope need not exist. The
[zero-volatility guide](product/DETERMINISTIC_GREEKS.md) separates
the mathematical limits from the API conventions.

At positive volatility, compare [vega](product/FRACTIONAL_VEGA.md)
with a centered change in signed position value. Include a separate
formula check. A shared input error can make the two reported quantities
look consistent. The original [portfolio comparison with QuantLib](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/portfolio_risk_quantlib_parity_v1.json)
covered positive volatility and whole-day maturities. It could not
test the zero-volatility branch.

## Which exercise dates are available?

The [two-step put](product/AMERICAN_EXERCISE.md) lets you choose now,
after one year or at expiry. Work backward from the terminal payoffs.
On the down branch, exercising after one year pays 75 and waiting is
worth 50 at that date. Keeping the right to choose matters.

For least-squares Monte Carlo, a later exercise on a training path
must remain a possible outcome of waiting at an earlier date.
The [earlier implementation](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/src/american.cpp#L506-L612)
removed such paths from the fit and never compared waiting with the
initial payoff. The revised implementation makes that decision during
training, then values the chosen rule on fresh paths.

The reported standard error measures sampling noise **given that rule**.
With antithetic sampling, the independent unit is the pair average.
The error excludes the cost of a poor exercise rule and the effect of
spacing the dates farther apart. Even a precise estimate of a policy
can fall below the value of immediate exercise.

## What did the grid solve?

A call on a stock paying no dividends can wait until expiry when
rates are nonnegative. Its European price gives an independent check
on the American solver. In the [worked example](product/AMERICAN_EXERCISE.md),
projected successive over-relaxation met a residual tolerance of
`1e-8` on an 81-node grid. The price was 0.419229 against a European
value of 0.320935.

A small residual checks the equations on that grid. Refine both space
and time, then vary the domain and boundary conditions. If a step fails
the tolerance, use `checked_price()` in C++ to reject the last iterate.
Python raises on `.price` and the CLI exits with an error.

## Read the Monte Carlo output

The simulation estimates delta by differentiating each path. For positive
volatility, vega weights the discounted payoff by the derivative of the
log density. The CLI keeps `gamma_pathwise` as the JSON key for the mixed
gamma estimator, which combines both methods. Python calls the same
quantity `gamma_mixed`.

## Related native tests

After [building the native tests](../README.md), run

```bash
build/unit_tests --gtest_filter='PDE.*:Barrier.ReinerRubinsteinParity'
```

The [finite-difference tests](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/tests/test_pde.cpp)
check selected grids, boundaries and starting steps. The
[barrier test](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/tests/test_barrier.cpp#L12-L28)
adds a down-and-in call to a matching down-and-out call with no rebate.
Their sum should equal the vanilla call. See [numerical results](Results.md)
for limits of the archived comparisons.
