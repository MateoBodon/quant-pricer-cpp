# quant-pricer-cpp

A C++20 library for pricing options and testing how a portfolio responds to
changes in spot, volatility, rates, dividends and time. The Python API prices
a batch in one call. For a large shock it reprices every position instead of
extrapolating from today’s sensitivities.

[Try the forward calculator](https://mateobodon.com/work/quant-pricer) ·
[Portfolio API and benchmarks](docs/product/DERIVATIVES_SYSTEM_HUB.md) ·
[Python example](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/python/examples/portfolio_risk.py) ·
[v0.4.0 release](https://github.com/MateoBodon/quant-pricer-cpp/releases/tag/v0.4.0)

## A correct price can hide a wrong delta

Take a one-year European call with spot **98**, strike **100**, a 5% rate,
a 1% dividend yield and zero volatility. The forward is **101.99946**.
The call will pay out under the model even though spot is below the strike.

The v0.4.0 price was right at **1.901941**. Its delta was zero. Move spot
from 98 to 99 and the same pricing function adds **0.990050** to the price.
That change exposes the bug. The price used the forward to decide exercise,
while delta used spot. Calendar theta also had the wrong sign.

![Call price is flat below spot 96.08 and then rises. At spot 98 its slope is 0.99005, even before spot reaches the strike of 100.](docs/images/forward-boundary.svg)

The [source correction](https://github.com/MateoBodon/quant-pricer-cpp/commit/fd52fa42d2c198630743f16e3406598610ee8f29)
uses the same exercise rule for price and risk. On a targeted grid of 448
positions away from the boundary, the number of rows with a mismatch fell
from **248 to zero**. Another 32 rows check the convention at an exact tie.

[Change the spot price](https://mateobodon.com/work/quant-pricer) and watch
the call move across the exercise boundary. To explore the full grid offline,
open [the local calculator](docs/images/zero-volatility.html) in a browser.
On GitHub, choose **Download raw file** first.
[How the 480 checks work](docs/product/DETERMINISTIC_GREEKS.md)

## Run the corrected source

The published **v0.4.0 wheels predate these fixes**. The source still
reports 0.4.0. This checkout pins the code, both Python checks and the
native tests for forward ties and large calendar theta.

Use a POSIX shell with Git, CMake, a C++20 compiler and Python 3.12.
The sparse checkout skips the repository’s historical data.

```bash
git clone --filter=blob:none --no-checkout https://github.com/MateoBodon/quant-pricer-cpp.git
cd quant-pricer-cpp
git sparse-checkout set benchmarks cmake external include python src tests docs/images docs/product
git checkout --detach e1eefdd32fd92a37b040dff6fec37b514e90b62e
git submodule update --init --recursive
```

### Python

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install .
python tests/test_zero_volatility_fast.py
python tests/test_fractional_vega.py -v
```

Expect `zero volatility: 0 of 480 rows failed` and two passing vega
tests. To inspect the one-year call
and compare a one-unit spot move with delta, run this in the same environment.

```python
import numpy as np
import pyquant_pricer as qp

# Call, quantity, spot, strike, rate, yield, volatility, years
book = np.array([[1, 1, 98, 100, 0.05, 0.01, 0, 1]], dtype=np.float64)
risk = qp.bs_portfolio_risk(book)
row = dict(zip(risk["position_columns"], risk["position_metrics"][0]))

# Spot return, absolute volatility/rate/yield shifts, elapsed years
shock = np.array([[1 / 98, 0, 0, 0, 0]], dtype=np.float64)
move = qp.bs_portfolio_scenarios(book, shock, detail=False)["portfolio_pnl"][0]
print(*(f"{x:.6f}" for x in (row["price"], row["delta"], row["theta"], move)))
# 1.901941 0.990050 -3.785898 0.990050
```

Here the price is linear between 98 and 99. A drop to 95 crosses the bend
in the chart. Delta alone then overstates the loss.

### Native tests

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DQUANT_ENABLE_OPENMP=OFF
cmake --build build --target unit_tests -j 1
build/unit_tests --gtest_filter='BlackScholes*:*PortfolioRisk*'
```

## Can a vega check miss nine hours?

A service can round a 1.375-day maturity to one day for vega and leave
prices unchanged. The [fractional-day example](docs/product/FRACTIONAL_VEGA.md)
shows why a whole-day test misses this injected error. The unmodified library passed
the fractional test. For one short-dated call, rounding time changes vega
from **4.330163 to 3.219876**. A small volatility bump recovers the
first value directly from the change in price.

## How fast is a batch?

On one Apple M3 Pro, the v0.4.0 evaluator took **4.94 ms** for 100,000 calls
and **9.96 ms** to reprice 20,000 positions under 16 shocks. These are
medians of seven runs after warm-up. The scalar Python loop did less work
on the first task. [Compare the workloads and raw timings](docs/product/DERIVATIVES_SYSTEM_HUB.md).
The correction above makes no new performance claim.

## Other engines

The [earlier reference guide](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/README.md#cli-examples)
preserves the command-line examples, model list, sanitizer instructions
and validation history. For zero-volatility risk and the exact scope of
the timings, use the current guide above.

- Compare analytic, Monte Carlo and finite-difference prices on the
  [four-strike example](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/artifacts/tri_engine_agreement.csv).
  The Monte Carlo estimates include standard errors.
- Try [analytic Heston batches](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/python/examples/quickstart.py).
  Markets use `(spot, strike, rate, dividend, time)` and parameters use
  `(kappa, theta, sigma, rho, v0)`. Broadcast one parameter row or one market
  row, or match rows pairwise. The process-wide four-worker budget is
  available through `heston_analytic_batch_policy()`. The separate Heston
  QE simulation has known bias. Its exponential variance branch can collapse
  positive draws to zero. See the [one-step calculation](https://github.com/MateoBodon/quant-pricer-cpp/blob/e1eefdd32fd92a37b040dff6fec37b514e90b62e/src/heston.cpp#L253-L263).
  Avoid using that simulation as a price reference.
- Browse the [C++ interfaces](https://github.com/MateoBodon/quant-pricer-cpp/tree/fd52fa42d2c198630743f16e3406598610ee8f29/include/quant)
  for SSVI, barriers, American exercise, simulation and grid methods.

The examples use synthetic inputs. Scenario P&L is conditional on your
shocks and model assumptions. It gives no probability of a loss.

[MIT license](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/LICENSE) ·
[Citation](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/CITATION.cff).
Codex generated the deterministic correction, its regression tests and
verification, and this illustrated guide.
