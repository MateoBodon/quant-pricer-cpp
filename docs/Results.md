# Numerical results and release history

<a name="which-results-still-hold"></a>

The v0.4.0 portfolio benchmark measured the cost of repricing a book.
A separate comparison checked prices and sensitivities against QuantLib.
Both used positive volatility. Neither could detect what happened when
the stock followed a deterministic path.

Later source changes corrected sensitivities, exercise decisions and a
biased adjustment in barrier Monte Carlo. The [published wheels](https://github.com/MateoBodon/quant-pricer-cpp/releases/tag/v0.4.0)
and their measurements remain unchanged. Use the [current source](../README.md)
for the corrected calculations.

## Price and hedge

On a [zero-volatility grid](product/DETERMINISTIC_GREEKS.md), all 480
release prices agreed with discounted payoffs. At least one sensitivity
failed on 280 positions. A single row could have several errors.
The [original comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/RESULTS.md)
breaks them down by column.

The corrected calculation matched both prices and sensitivities on that
grid. Its exact ties all had equal interest rates and dividend yields.
Separate native tests cover unequal rates, overflow and cancellation.
A [fractional-day check](product/FRACTIONAL_VEGA.md) tests vega with
positive volatility.

**Knock-out options.** With spot equal to strike and zero rates,
a control applied only to surviving paths turned a call payoff into a put.
In the [down-and-out example](Validation.md), the old default returned
about 0.0111 against an analytic call price of 4.0988. Reusing the same
paths without that adjustment gave 4.0311 with a standard error of 0.0805.
The current engine ignores the control for barriers. On older versions,
disable it explicitly before repeating the calculation.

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

<a name="what-the-older-numerical-records-show"></a>

## Reading the archived calculations

The [archived run manifest](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/manifest.json)
records numerical experiments on model inputs. The tables test different
parts of the library. They need different references.

**European call prices.** Across [four strikes](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/tri_engine_agreement.csv),
the largest absolute differences from Black–Scholes were 0.007545
price units for Monte Carlo with [60,000 antithetic pairs](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/scripts/tri_engine_agreement.py#L60-L75) and 0.000587 for the
finite-difference solver.

**Monte Carlo sensitivities.** The [Greeks table](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/mc_greeks_ci.csv)
reports estimates and intervals from 100,000 antithetic pairs. It contains no
analytic column to check coverage. The old plot doubled each
interval's half-width. For example, the recorded vega is 38.3904
with endpoints 37.2521 and 39.5287. For new plots the script uses the recorded
endpoints directly. The original table's `Gamma (pathwise)`
row is the mixed pathwise and likelihood-ratio estimate.

**Grid refinement.** The [401 × 400 grid](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/pde_order_slope.csv)
had a price error of 0.001157. The fitted log error slope was −2.012.
The [script](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/scripts/pde_order_slope.py#L139-L158)
compared the signed slope with a positive band of 1.5 to 2.5.
The manifest records `slope_in_band: false`. The [separate timing table](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/bench/bench_pde_order.csv)
repeats one error at every resolution. In the [wall-time run](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/bench/bench_pde_walltime.csv),
all three reported call prices are effectively zero. For the
[specified contract](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/benchmarks/bench_pde.cpp#L8-L27)
the lower bound alone is `100 exp(−0.01) − 100 exp(−0.03) ≈ 1.96`.
Those timings cannot support a speed claim for a correctly priced call.

<a name="heston-strike-check"></a>

### Heston prices across strikes

A call struck at 106 pays at least as much as a call struck at 108
on every path. With seven days left, the native analytic method gives
the opposite ranking. Both prices look plausible in isolation.

| Strike | Native call | QuantLib call |
| ---: | ---: | ---: |
| 106 | 0.000774 | 0.004485 |
| 108 | 0.002076 | 0.000202 |

The comparison uses the same annual rates and 7/365 years to expiry.
QuantLib 1.42.1 used the analytic Heston engine with adaptive
integration and a second engine with exponential fitting.
Reintegrating the native characteristic function with adaptive
quadrature also restores the order. The fixed 32-point rule misses
part of the integral for these short maturities.

```python
import pyquant_pricer as qp

m = qp.HestonMarket()
m.spot, m.rate, m.dividend, m.time = 100, .0375, .0125, 7 / 365
h = qp.HestonParams()
h.kappa, h.theta, h.sigma, h.rho, h.v0 = 2.1, .0529, .38, -.55, .0324
for strike in (106, 108):
    m.strike = strike
    print(strike, qp.heston_call_analytic(m, h))
```

Check the price across nearby strikes before interpreting an implied
volatility. An increasing call price rules out the result immediately.
A decreasing price alone cannot establish accuracy.

**Heston simulation.** In the [base case](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/heston_qe_vs_analytic.csv)
with 64 steps and 80,000 paths, the quadratic-exponential estimate
was 8.81843 against 7.68842 analytically. The [variance update](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/src/heston.cpp#L253-L263)
can turn positive exponential draws into zeros. Avoid this simulation
as a reference. The observed gap alone cannot isolate its cause.

**Heston calibration.** The [standalone Python routine](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/data/README.md)
can return a negative call price for an ordinary set of parameters.
It uses its own formula. The native analytic interface takes parameters
as inputs and performs no calibration.

### Archived QuantLib comparison

The [older comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/ql_parity/ql_parity.csv)
contains three prices. All three absolute gaps are below 0.01 price
units. The [date conversion](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/scripts/ql_parity.py#L69-L78)
gives QuantLib 182 days for the half-year call. The CLI receives 0.5
years. This mismatch alone can change a price. The down-and-out call
uses the [finite-difference engine](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/scripts/ql_parity.py#L175-L185),
so this comparison says nothing about the Monte Carlo stock control.

<a name="did-sobol-sampling-reduce-error-at-equal-time"></a>

## Sobol sampling and the timing comparison

For a one-year European call at the money, the root mean square
error across 16 digitally shifted runs was **0.03543** in forward
order and **0.00161** with a Brownian bridge. Both used 4,096 pairs
per run and the same 64 dates. With a bridge the first draw sets the
only price the payoff needs. That advantage depends on the contract.
The [calculation](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Validation.html#sobol-sampling-and-the-first-path)
gives every input and the corresponding pseudorandom estimates.

The [native comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/benchmarks/bench_mc.cpp)
holds sample size fixed and reports elapsed time separately. It gives
both methods the same observation dates, including all 64 fixings of
the Asian call. Each standard error describes the mean of 16 prices.
A bias that affects every run can leave that error small.

### Historical projections

The [equal-time table](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/qmc_vs_prng_equal_time.csv)
does not measure pricing error against a reference. The [Python generator](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/scripts/qmc_vs_prng_equal_time.py#L106-L255)
calls the sample standard deviation across replicates `rmse`. That
measures dispersion across repetitions and leaves out bias.

The run used six replicates per path count. The generator estimated
time per path and imposed inverse square root scaling on both methods.
The ratios therefore repeat across the projected budgets for each payoff.
The [current Python script](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/scripts/qmc_vs_prng_equal_time.py)
preserves the projection columns for older readers. Its chart and
companion `_measurements.csv` now show actual timings and price
dispersion at each path count.

The [separate barrier benchmark](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/benchmarks/bench_mc.cpp#L127-L169)
requested the terminal stock control for a down-and-out call. The
[archived rows](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/docs/artifacts/bench/bench_mc_equal_time.csv)
record timings and estimated sampling errors. They cannot establish
accuracy for the intended payoff. Keep those rows separate from any
rerun with the corrected solver.

<a name="what-the-v040-timings-measure"></a>

## The v0.4.0 portfolio timings

The [July 2026 benchmark](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/portfolio_risk_benchmark_v1.json)
used generated inputs on one Apple M3 Pro. After one warm-up, the
median of seven runs was 4.94 ms for risk on 100,000 calls and 9.96 ms
for repricing 20,000 positions under 16 shocks.

The scalar Python loop returned less information on the risk task.
For the shocks, both paths returned aggregate P&L. Neither requested
position attribution. The [workload definitions and ranges](product/DERIVATIVES_SYSTEM_HUB.md)
belong to the [original build](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/portfolio_risk_release_v040.json).
A new build or a tail latency claim needs a separate measurement.

The [original release record](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/PROGRESS.md?plain=1#L135-L142)
also records the first risk benchmark falling short of its 10× target
and two failures in the locked SSVI hedge checks. The portfolio tests
cannot resolve those failures.
