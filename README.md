# quant-pricer-cpp

A C++20 library for pricing options, measuring sensitivities and
repricing portfolios under shocks. Python uses the same solvers.

## When does the call start to gain value?

A one-year European call has spot 98, strike 100, a 5% interest rate,
a 1% dividend yield and zero volatility. The v0.4.0 library got the
price right at **1.901941**. Its delta was zero. Yet raising spot from
98 to 99 increased the price by **0.990050**.

The price used the forward to decide whether the call would pay out.
Delta used spot. The forward is `98 × exp(0.05 − 0.01) = 101.999456`,
above the strike. The call starts gaining value at a spot price of about
96.08, well before spot reaches 100.

![The call price rises from a bend near 96.08. At spot 98 its slope is 0.99005.](docs/images/forward-boundary.svg)

The corrected delta is `exp(−0.01)`. It predicts the change to 99
exactly because the price is linear over that move. A drop to 95
crosses the bend. Delta predicts a loss of 2.970150, more than the
entire option price. Repricing gives a model loss of 1.901941.

[Move the spot price](https://mateobodon.com/work/quant-pricer) ·
[Offline calculator](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/images/zero-volatility.html) ·
[Derive the Greeks](docs/product/DETERMINISTIC_GREEKS.md)

For the offline calculator, choose **Download raw file** on GitHub
and open the saved HTML in a browser. The calculators use the formulas.
The Python checks below exercise the compiled library.

## When is waiting worth less than exercising?

A put with strike 125 and spot 20 pays **105** today. Suppose the holder
may also exercise in one year or two, and a dollar grows to 1.25 each
year. Even if the stock falls to zero, waiting is worth at most
`125 / 1.25 = 100` today. The decision follows from the payoff bound.

The old least-squares Monte Carlo solver skipped today's decision.
It also dropped some paths from an earlier fit because they would
exercise later. The revised solver allows an earlier stop to replace
a later one. It learns the exercise rule on one set of paths and
values it on fresh paths.

[Work through a two-step tree](docs/product/AMERICAN_EXERCISE.md)
where waiting wins instead. At spot 100, the right to decide again
next year adds 9 to the better of exercising now and waiting to expiry.

## Run the corrected source

The [v0.4.0 wheels](https://github.com/MateoBodon/quant-pricer-cpp/releases/tag/v0.4.0)
predate both corrections. The source still reports 0.4.0. Use this
revision in a fresh directory with Git, CMake, a C++20 compiler and
Python 3.12 in a POSIX shell.

```bash
git clone --filter=blob:none --no-checkout https://github.com/MateoBodon/quant-pricer-cpp.git
cd quant-pricer-cpp
git sparse-checkout set benchmarks cmake external include python src tests docs/images docs/product
git checkout --detach 8b55b3e4f27e6aeac5667232a7e6b74dcc1c128b
git submodule update --init --recursive
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install .
python -IB python/examples/check_american_exercise.py
python -IB tests/test_zero_volatility_fast.py
```

Look for **34** and **24** as the two present values in the tree, then
the decision to take **105** at spot 20. The final command checks
prices and sensitivities against discounted cash flows. Expect
`zero volatility: 0 of 480 rows failed`.

To check the hedge directly, run this in the same environment.

```python
import numpy as np
import pyquant_pricer as qp

# Call, quantity, spot, strike, rate, yield, volatility, years
book = np.array([[1, 1, 98, 100, 0.05, 0.01, 0, 1]], dtype=np.float64)
risk = qp.bs_portfolio_risk(book)
row = dict(zip(risk["position_columns"], risk["position_metrics"][0]))

# Spot return, volatility shift, rate shift, yield shift, elapsed years
shocks = np.array([[1 / 98, 0, 0, 0, 0], [-3 / 98, 0, 0, 0, 0]])
pnl = qp.bs_portfolio_scenarios(book, shocks, detail=False)["portfolio_pnl"]
print(*(f"{x:.6f}" for x in (row["price"], row["delta"], *pnl)))
# 1.901941 0.990050 0.990050 -1.901941
```

### Native tests

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DQUANT_ENABLE_OPENMP=OFF
cmake --build build --target unit_tests quant_cli -j 1
build/unit_tests --gtest_filter='BlackScholes*:PortfolioRisk.*:AmericanFast.*'
build/quant_cli bs 98 100 0.05 0.01 0 1 call --json
build/quant_cli bs 99 100 0.05 0.01 0 1 call --json
```

The two CLI prices print as 1.90194 and 2.89199. Run `build/quant_cli`
without arguments for the other engines. To check memory and undefined
behavior on supported compilers, configure a separate build directory
with `-DQUANT_ENABLE_SANITIZERS=ON`.

## Price several Heston contracts

For the [analytic batch functions](https://github.com/MateoBodon/quant-pricer-cpp/blob/8b55b3e4f27e6aeac5667232a7e6b74dcc1c128b/python/examples/quickstart.py),
pass markets as `(spot, strike, rate, dividend, time)` and model
parameters as `(kappa, theta, sigma, rho, v0)`. To price several strikes
with the same model, supply one parameter row. To compare models on a
single contract, supply one market row. Otherwise, the rows pair up.

Concurrent calls share a process-wide four-worker budget. Inspect
`heston_analytic_batch_policy()` before adding parallel workers.

## Check the assumptions

- [Portfolio API](docs/product/DERIVATIVES_SYSTEM_HUB.md) covers units,
  position attribution and aggregate scenario P&L. A specified shock
  carries no probability.
- The [numerical results](docs/Results.md) separate the release timings
  from the source fixes. The Heston quadratic-exponential simulation
  has a known variance update error. Avoid it as a pricing reference.
- [Validation](docs/Validation.md) explains why a converged grid price
  can be 31% too high and what a simulation error measures.

[MIT license](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/LICENSE) ·
[How to cite the source](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/CITATION.cff) ·
[Contributing](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/CONTRIBUTING.md)

Codex implemented and tested the sensitivity and exercise fixes and
prepared these guides.
