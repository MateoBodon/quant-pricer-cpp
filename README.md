# Option pricing and portfolio risk

<a name="quant-pricer-cpp"></a>

The C++20 library prices options, calculates their sensitivities and
reprices a portfolio under changes in spot, volatility, interest rates
and time. The Python interface gives you each position’s contribution
to the total gain or loss.

[Install from source](https://github.com/MateoBodon/quant-pricer-cpp#run-the-corrected-source) ·
[Portfolio example](docs/product/DERIVATIVES_SYSTEM_HUB.md) ·
[Guides and C++ reference](https://mateobodon.github.io/quant-pricer-cpp/)

## A put that gains when the stock rises

This up-and-in put pays only if the stock reaches 120 and finishes
below the strike of 105. Before the first hit, a rising stock makes
activation more likely. After a hit, the contract is an ordinary put.

Delta measures how the option price changes with the stock price.
At 100, before the first hit, the earlier solver priced the put
correctly to the cent but reported a delta of **−0.602**. The
correct slope is **+0.100**.

![Delta at spot 100 is +0.100 before activation and −0.496 after it. The open circle is the limiting delta just before the stock reaches 120.](docs/images/barrier-delta.svg)

At 120 the put switches to the lower curve. The open circle marks
the limit just before activation. With one year left, 25% volatility,
a 2% interest rate and no dividends, a rise from 100 to 101 adds
**0.1030** to the put before activation. After a hit, the same move
reduces its value by **0.4881**.

[Change the stock price or barrier history](https://mateobodon.github.io/quant-pricer-cpp/docs/images/barrier-put.html) ·
[Derive the hedge](docs/product/BARRIER_PUT.md)

<a name="when-does-the-call-start-to-gain-value"></a>

## Delta and full repricing

A one-year call with strike 100 can have a positive delta even at
spot 98 and zero volatility. With a 5% interest rate and a 1% dividend
yield, the stock finishes above the strike in the model. A move from
98 to 99 adds **0.99005** to the call price. The v0.4.0 release priced
both spots correctly but reported zero delta at 98.

[Move spot across the exercise boundary](https://mateobodon.github.io/quant-pricer-cpp/docs/images/zero-volatility.html)
or [derive the corrected delta](docs/product/DETERMINISTIC_GREEKS.md).

<a name="when-is-waiting-worth-less-than-exercising"></a>

## Early exercise

For a put, today's payoff can exceed the present value of holding to
expiry. That still leaves a third choice. The holder can wait for the
next exercise date and decide then. In the [two-step tree](docs/product/AMERICAN_EXERCISE.md),
that choice is worth **34**, compared with **25** for immediate exercise
and **24** for holding to expiry.

## Run the corrected source

The [v0.4.0 wheels](https://github.com/MateoBodon/quant-pricer-cpp/releases/tag/v0.4.0)
predate the corrections to sensitivities, early exercise, barriers,
Asian options, Sobol sampling, Heston pricing, implied volatility
and risk statistics.
The version string is still 0.4.0.
Record the commit from `git rev-parse HEAD` with your results.

Start in a fresh directory with Git, CMake, a C++20 compiler and
Python 3.12. These commands use a POSIX shell and a sparse checkout.

```sh
git clone --depth=1 --filter=blob:none --sparse https://github.com/MateoBodon/quant-pricer-cpp.git
cd quant-pricer-cpp
git sparse-checkout set benchmarks cmake \
    external include python scripts src tests \
    docs/images docs/product
git submodule update --init --recursive
git rev-parse HEAD
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install .
python -IB python/examples/portfolio_risk.py
```

The example holds two long call positions and a short put at different
strikes. When spot falls 10%, volatility rises eight percentage points,
the rate rises one percentage point and one day passes, the book loses
**1,186.35** model price units. The short put accounts for **654.37**
of the loss.

For a larger book, use the batch interface to return one total per
scenario. The [v0.4.0 benchmark](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/product/DERIVATIVES_SYSTEM_HUB.md#what-the-benchmark-measured)
compares this call with a loop over positions and shocks in Python.

To check the sensitivities and exercise decisions, run

```sh
python -IB tests/test_zero_volatility_fast.py
python -IB python/examples/barrier_put.py
python -IB python/examples/check_american_exercise.py
```

The first command checks the slopes against discounted cash flows.
The second compares two barrier puts with the ordinary put they
replicate. The last traces the exercise decision through a tree
and checks how an American call price changes on finer grids.

### Native tests

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DQUANT_ENABLE_OPENMP=OFF
cmake --build build --target unit_tests quant_cli -j 1
build/unit_tests --gtest_filter='BlackScholes*:PortfolioRisk.*:AmericanFast.*:Barrier.*'
build/unit_tests --gtest_filter='Asian.*:RiskBacktest.*:Lookback.*:MonteCarloFast.*'
build/unit_tests --gtest_filter='HestonAnalytic.*'
build/quant_cli bs 98 100 0.05 0.01 0 1 call --json
build/quant_cli bs 99 100 0.05 0.01 0 1 call --json
```

The two call prices round to 1.90194 and 2.89199.
The [build guide](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/RUNBOOK.md)
covers linking from CMake, running the full suite and diagnosing a stale
installation.

## A 99% loss forecast for the euro

On **29 of 1,023 reporting days** in 2022–25, the euro’s loss
against the dollar exceeded the model’s threshold. A 99% forecast
would average about ten breaches. Fourteen came in 2022 alone.

[Compare the years](https://mateobodon.github.io/quant-pricer-cpp/docs/images/euro-coverage.html)
or [repeat the test](docs/Coverage.md) with the daily forecasts.
To see how often the test itself raises a false alarm, run this
command with Python 3.12. It needs no packages or market data.

```sh
python3 scripts/coverage_exact.py --alpha 0.99 --trials 250
```

With 250 independent forecasts, the usual 5% test rejects a
correct model **9.48%** of the time. It flags a year without a
single breach, an outcome with an 8.11% chance under the model.

## Implied volatility from a rounded price

A seven-day European call with spot 100, strike 90 and no interest
or dividends is worth 10.00004397 at 20% annual volatility. Earlier
builds printed 10. Passing that number back to the solver gave
0.0001%. The command now keeps enough digits to recover 20%.

If the original quote was only precise to the nearest cent, 10.00
fits a range from zero to about 28.90%. [Change the quote precision](https://mateobodon.github.io/quant-pricer-cpp/docs/images/implied-volatility.html)
or [compute both limits](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/product/IMPLIED_VOLATILITY.md).

With just one day left, even the full call price rounds to 10 in
double precision. The corresponding put keeps the time value.
Use `bs_iv_put` on that price to recover the original volatility.

## Check a simulation against a known price

A simulation valued a call on a stock worth 100 at **6,926.72**. The
first simulated path took the same extreme shock on every date.
Its antithetic partner took the opposite shock 64 times in a row.
The [calculation](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Validation.html#sobol-sampling-and-the-first-path)
shows how the pair dominated the average and why a single Sobol run
cannot give an ordinary sampling error.

```sh
build/quant_cli mc 100 100 0 0 .2 1 \
    4096 17 1 sobol none 64 --no_cv --json
python -IB python/examples/sobol_call.py
```

The first command now gives **7.98206** against an analytic price
of **7.96557**. The second repeats the comparison over independent
seeds. Switch from forward order to a Brownian bridge and the
first draw fixes the terminal stock price. The other draws matter
for contracts that depend on the path.

For a call on an average, each observation matters. The
[Asian call example](docs/Asian.md) bounds the
price without drawing a single path. Compare the first 16 estimates
with those bounds, then repeat the calculation with fresh seeds.

## Check a Heston price across strikes

A call with a strike of 106 pays at least as much as a call struck
at 108 on every path. The old integration rule reversed their prices
with seven days left. The [two-strike check](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Results.html#heston-strike-check)
shows how the error arose. The [comparison with QuantLib](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Validation.html#heston-reference)
checks the full price curve, including the puts.

For several contracts, pass two matrices to `heston_call_metrics_batch`.
The [Python example](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/python/examples/quickstart.py)
uses one parameter row for three markets.

- Market rows contain `(spot, strike, rate, dividend, time)`.
- Model rows contain `(kappa, theta, sigma, rho, v0)`.

The function pairs rows in order and reuses a single row on either
side. It returns each call price and its Black–Scholes implied
volatility. Use `heston_call_metrics_grid` for every combination.
Both functions share a process-wide four-worker budget. Inspect
`heston_analytic_batch_policy()` for the worker limits.

To [compare fits across dates](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/data/README.md#fit-several-dates),
supply one option surface per date. The optimizer starts from the
same guesses each time. Check where an estimate reaches a limit
before interpreting a flat stretch of the chart.

<a name="check-the-assumptions"></a>

## Numerical limits

- Near a Heston call’s price bounds, rounding can erase the time
  value needed to infer volatility. Use `heston_calls_analytic_batch`
  for prices alone. If you fitted parameters with an earlier version,
  [check the pricing routine](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/data/README.md)
  before fitting again.
- Recheck [barrier sensitivities](docs/product/BARRIER_PUT.md)
  from older grids. A knock-in could have the right price to the
  cent and the wrong sign for delta. Check gamma again on a finer
  grid, especially at low volatility.
- On earlier builds, set `control_variate` to false for barrier Monte
  Carlo. A [knock-out call](docs/Validation.md) could otherwise produce
  the payoff of a put.
- Reprice [Asian calls](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/Design.md#asian-calls)
  from earlier builds if you used the geometric control, geometric
  averaging or a floating strike.
- Recompute [expected shortfall](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/Design.md#expected-shortfall)
  from the original sample. Earlier versions could include one extra
  loss. For [VaR coverage](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/Design.md#var-coverage),
  pass the confidence level as `alpha` and rerun the original sequence
  of breach indicators.

See the [numerical results](docs/Results.md) for the release history
and [known issues](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/project_state/KNOWN_ISSUES.md)
for open questions.

[MIT license](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/LICENSE) ·
[Citation](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/CITATION.cff) ·
[Contributing](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/CONTRIBUTING.md)

Codex prepared the guides, the independent Asian price check
and the exact coverage tests, including the euro analysis.
It also implemented and tested the corrections to sensitivities,
barrier pricing, exercise decisions, Heston pricing and calibration,
implied volatility, Monte Carlo estimates and risk statistics.
