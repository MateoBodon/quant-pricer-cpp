# European portfolio risk and stress

Use `bs_portfolio_risk` to ask how a book responds to small changes.
Use `bs_portfolio_scenarios` to ask what it would be worth after a specific
shock. The second function applies the shock to each position and runs
Black–Scholes again. A shock can move a contract through its strike or all
the way to expiry, where a local approximation can be misleading.

**Version note.** The [v0.4.0 release](https://github.com/MateoBodon/quant-pricer-cpp/releases/tag/v0.4.0)
has a zero-volatility sensitivity bug. The [deterministic case study](DETERMINISTIC_GREEKS.md)
explains the source correction and its limits. The timings below belong
to the original v0.4.0 evaluation.

## API contract

The [Python example](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/python/examples/portfolio_risk.py)
uses contiguous `float64` matrices. The [C++ API](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/include/quant/portfolio.hpp)
uses vectors of `VanillaPosition` and `MarketShock`.

| Input | Columns in order |
| --- | --- |
| Positions | type, quantity, spot, strike, rate, dividend yield, volatility, years to expiry |
| Shocks | spot return, volatility shift, rate shift, yield shift, elapsed years |

Type is 1 for calls and −1 for puts. A negative quantity is a short.
Rates and dividend yields compound continuously. Spot moves by a fraction,
so −0.10 removes 10%. The next three shifts are additive, so +0.01 adds
one percentage point. Time remaining floors at zero.

**Risk.** Each row gives a unit price, then quantity-weighted value, delta,
gamma, vega, theta and rho. Totals sum the last six columns. Vega and rho
are per unit change in volatility and rate. Multiply by 0.01 for a
one-percentage-point approximation. Calendar theta is per year. Summing
deltas across unrelated underliers can obscure exposure. Group by underlier
before interpreting that total.

**Scenarios.** Each output is the change in value from the original book.
`detail=False` returns one P&L per shock and leaves `position_pnl` as
`None`. With `detail=True`, attribution adds a dense matrix with one row
per shock and one column per position. For 16 shocks and 20,000 positions,
the totals take 128 bytes and that extra matrix takes 2,560,000 bytes.
These are array payloads. The benchmark process peaked at 121,831,424 bytes.

The [implementation](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/src/portfolio.cpp)
rejects empty books, invalid types, nonfinite inputs, nonpositive spot
or strike, negative time or volatility, spot returns at or below −100%,
negative elapsed time and negative shocked volatility. Finite inputs can
still overflow intermediate calculations at extreme magnitudes.

## What the benchmark measured

The [benchmark script](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/scripts/benchmark_portfolio_risk.py)
timed a native batch against a Python loop calling scalar C++ bindings.
Each method ran once to warm up and seven times for measurement. The table
shows medians with the full observed range in parentheses, in milliseconds.

| Workload | Batch | Python loop |
| --- | ---: | ---: |
| Risk, 100,000 calls | 4.94 (4.55–5.00) | 99.63 (98.32–103.25) |
| Stress, 20,000 positions × 16 shocks | 9.96 (9.93–10.07) | 278.08 (275.63–288.28) |

**Risk.** The batch handled 20.25 million calls per second. It reused
discounts, normal densities and CDF inputs across price and five Greeks.
The loop made four calls per option for price, delta, gamma and vega,
adding them to one accumulator. The batch also supplied theta, rho,
separate position outputs and totals. The 20.18× timing ratio compares
different amounts of work. It cannot isolate the effect of C++ arithmetic
or predict a gain over optimized array code.

**Stress.** Both paths repriced the same mixed book and returned aggregate
P&L. The largest absolute difference was `4.37e-11`. The batch processed
32.13 million position–shock pairs per second, a 27.92× ratio against
the scalar loop. Neither timing includes detailed attribution.

The [raw timings](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/artifacts/portfolio_risk_benchmark_v1.json)
come from an Apple M3 Pro with Apple clang 21, Python 3.12.2 and NumPy 2.5.0
on July 15, 2026. Seven runs on one host give little information about
tail latency or other hardware. The [build record](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/artifacts/portfolio_risk_release_v040.json)
identifies the tested wheel from commit `60c4e9da` and its digest.

## Numerical checks

The [QuantLib comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/tests/test_python_portfolio_risk_fast.py)
used 60 positive-volatility positions and 72 scenario cells. The
[largest absolute differences](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/artifacts/portfolio_risk_quantlib_parity_v1.json)
were `3.91e-14` for price, `3.40e-12` for a Greek (theta), `2.06e-13` for
position P&L and `2.66e-13` for portfolio P&L. A zero shock returned zero.

The 32 concurrent scenario replays matched numerically. The JSON field
says `bitwise_identical`, but the evaluator used NumPy array equality,
which treats positive and negative zero as equal. The release check alone
cannot establish bytewise identity.

The original evaluation also reported 89 FAST passes, one RNG skip and two
failures in locked SSVI hedge checks. The [later regression run](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/TESTS.md)
had a different test selection. Its passing count cannot resolve the older
failures.

The portfolio API covers European calls and puts with user-supplied shocks.
It assigns no probabilities and models neither surface dynamics nor
early exercise. A scenario result alone gives no evidence of forecast
accuracy or hedging performance.
