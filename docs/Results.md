# Which results still hold?

The [v0.4.0 release](https://github.com/MateoBodon/quant-pricer-cpp/releases/tag/v0.4.0)
priced the zero-volatility calls and puts on a targeted grid correctly.
Some of the sensitivities implied the wrong hedge. The source corrections
also change how the American solver chooses when to exercise. The
[README](../README.md) pins the source needed to check both results.

## Price and hedge

In the [original comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/RESULTS.md),
one wrong output counted as a failed position. Several Greeks could fail
on the same row.

| Zero-volatility positions | v0.4.0 failures | Corrected source |
| --- | ---: | ---: |
| Away from the exercise boundary | 248 of 448 | 0 of 448 |
| Exactly at the boundary | 32 of 32 | 0 of 32 |

The [cash-flow calculation](product/DETERMINISTIC_GREEKS.md) explains
why the forward determines exercise. The tie rows check conventions
at a bend in the price function. They all have equal rates and yields.
Separate native tests cover unequal rates, overflow and cancellation.
The [fractional-time check](product/FRACTIONAL_VEGA.md) tests vega at
positive volatility.

## Exercise decisions

A two-step put is worth 25 if exercised now, 24 today if held to
expiry and 34 with the option to decide again after one year. These
are exact values for the [specified binomial tree](product/AMERICAN_EXERCISE.md).
The simulation uses lognormal moves, so the tree value cannot serve as
its reference.

A second check uses a call on a stock paying no dividends. At a
nonnegative rate, the option to exercise early adds no value.
For the call in the guide the European price is 0.320935. With 80
time steps, increasing the spatial grid from 81 to 321 nodes reduced
the absolute price error from 0.098294 to 0.006249. Both grids met
the same iteration tolerance. The grid still matters after the
iterations converge.

## What the older numerical records show

The [archived run manifest](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/manifest.json)
and the linked tables below describe earlier calculations. These are
numerical diagnostics on model inputs. They say nothing about market
fit or execution.

- **European calls.** Across [four strikes](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/tri_engine_agreement.csv),
  the largest absolute differences from Black–Scholes were 0.007545
  price units for Monte Carlo with 60,000 paths and 0.000587 for the
  finite-difference solver. The [separate Greeks table](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/mc_greeks_ci.csv)
  reports estimates and intervals from 100,000 antithetic pairs. It contains no
  analytic column to check coverage. The old plot doubled each
  interval's half-width. For example, the recorded vega is 38.3904
  with endpoints 37.2521 and 39.5287. The corrected plot uses the two
  recorded endpoints directly. The original table's `Gamma (pathwise)`
  row is the mixed pathwise and likelihood-ratio estimate.
- **Grid refinement.** The [401 × 400 grid](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/pde_order_slope.csv)
  had a price error of 0.001157. The fitted log error slope was −2.012.
  The [script](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/scripts/pde_order_slope.py#L139-L158)
  compared the signed slope with a positive band of 1.5 to 2.5.
  The manifest records `slope_in_band: false`. The [separate timing table](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/bench/bench_pde_order.csv)
  repeats one error at every resolution. In the [wall-time run](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/bench/bench_pde_walltime.csv),
  all three reported call prices are effectively zero. For the
  [specified contract](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/benchmarks/bench_pde.cpp#L8-L27)
  the lower bound alone is `100 exp(−0.01) − 100 exp(−0.03) ≈ 1.96`.
  Those timings cannot support a speed claim for a correctly priced call.
- **Heston simulation.** In the [base case](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/heston_qe_vs_analytic.csv)
  with 64 steps and 80,000 paths, the quadratic-exponential estimate
  was 8.81843 against 7.68842 analytically. The [variance update](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/src/heston.cpp#L253-L263)
  can turn positive exponential draws into zeros. Avoid this simulation
  as a reference. The observed gap alone cannot isolate its cause.
- **QuantLib.** The [older comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/ql_parity/ql_parity.csv)
  contains three prices. All three absolute gaps are below 0.01 price
  units. The [date conversion](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/scripts/ql_parity.py#L69-L78)
  gives QuantLib 182 days for the half-year call. The CLI receives 0.5
  years. Matching the tenor matters even for a vanilla option.

## Did Sobol sampling reduce error at equal time?

The [equal-time table](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/qmc_vs_prng_equal_time.csv)
cannot settle that question. Its [Python generator](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/scripts/qmc_vs_prng_equal_time.py#L106-L255)
calls the sample standard deviation across replicates `rmse`. That
measures dispersion and omits bias against a reference price.

The run used six replicates per path count. The generator estimated
time per path and imposed inverse square root scaling on both methods.
The ratios therefore repeat across the projected budgets for each payoff.
A fair comparison would time each method at those budgets, retain
independent replicates and measure errors against a common reference.

## What the v0.4.0 timings measure

The [July 2026 benchmark](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/portfolio_risk_benchmark_v1.json)
used generated inputs on one Apple M3 Pro. After one warm-up, the
median of seven runs was 4.94 ms for risk on 100,000 calls and 9.96 ms
for repricing 20,000 positions under 16 shocks.

The scalar Python loop returned less information on the risk task.
For the shocks, both paths returned aggregate P&L. Neither requested
position attribution. The [workload definitions and ranges](product/DERIVATIVES_SYSTEM_HUB.md)
belong to the [original build](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/portfolio_risk_release_v040.json).
They give no estimate of tail latency or performance after the fixes.

The [original release record](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/PROGRESS.md?plain=1#L135-L142)
also preserves the first risk benchmark's miss against its 10× target
and two failures in the locked SSVI hedge checks. The portfolio tests
cannot resolve those failures.
