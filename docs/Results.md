# Numerical results and release history

<a name="which-results-still-hold"></a>

The v0.4.0 portfolio benchmark measured the cost of repricing a book.
A separate comparison checked prices and sensitivities against QuantLib.
Both used positive volatility. Neither could detect what happened when
the stock followed a deterministic path.

Later source changes corrected sensitivities, exercise decisions,
Heston prices and the treatment of barriers in several engines. The [published wheels](https://github.com/MateoBodon/quant-pricer-cpp/releases/tag/v0.4.0)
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

**Barrier hedges.** The earlier [knock-in put calculation](product/BARRIER_PUT.md)
gave a negative delta at spot 100. The price actually rises as spot
approaches the barrier. The grid now distinguishes the two contracts
and returns the same price whether or not the caller asks for Greeks.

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

The earlier integrator assigned the higher price to the call with
the higher strike. Both calls expire on the same day. Whatever the
stock does, the call struck at 106 pays at least as much as the one
struck at 108. The correction moved the two prices in opposite
directions.

- At strike **106**, the price rose from 0.000774 to **0.004485**.
- At strike **108**, the price fell from 0.002076 to **0.000202**.

For these seven-day options, high frequencies still contribute to
the price. The earlier
[32-point integration rule](https://github.com/MateoBodon/quant-pricer-cpp/blob/2bc7c4f3be2d830a7a6443b155d2c1c8f9eb471c/src/heston.cpp)
missed part of that contribution. The current solver refines the integration over finite
intervals and separately bounds the discarded tail. Repeating the
calculation with QuantLib 1.42.1 gave the same two prices to the
precision shown, using both adaptive integration and exponential
fitting.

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

The [full comparison](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Validation.html#heston-reference)
includes both calls and puts. A price can pass the ordering test
and still be wrong. In the checker’s calm case, the old rule priced the one-day call
at strike 100 at 0.13822. The reference price was 0.25110.

<a name="heston-simulation"></a>

### The effect of a negative variance step

At zero variance a volatility shock disappears. In a simulation,
even a short time step can produce a negative variance estimate.
Two common fixes give different prices. Clipped Euler replaces
that estimate with zero. Full truncation keeps it and uses zero
only where the next calculation needs a nonnegative variance.

In the base case, a one-year call at spot and strike 100,
switching from clipped Euler to full truncation closed almost
all of the gap. At 64 steps, full truncation and
the quadratic-exponential method with a martingale correction
(QE-M) had nearly the same root mean square error, 0.0670 and
0.0664 respectively, compared with 0.1609 for clipped Euler.

The gap between full truncation and QE-M widens for two other
calls. The one-year contract has larger shocks to variance. The
six-month contract starts at a lower variance. Other parameters
also change, so the differences cannot be attributed to a single
input.

| Method | One year | Half year |
| --- | ---: | ---: |
| Clipped | 1.2579 | 1.0662 |
| Full | 0.1075 | 0.1294 |
| QE-M | 0.0531 | 0.0256 |

Each entry gives the 64-step root mean square error in price
units against the analytic integral. Each method used the same
16 seeds and 8,192 antithetic pairs per seed. The [step comparison](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Validation.html#heston-reference)
includes every grid from 8 to 128 steps. The estimates depend on
the contracts and the sampling budget.

The [archived base run](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/heston_qe_vs_analytic.csv)
used 80,000 pairs, 64 steps and seed 2025. It priced the call at
8.81843 against 7.68842 analytically. A sign error could erase
positive variance draws. Restoring those draws and correcting the
stock update together gave **7.68500** with a sampling standard
error of **0.02104**. One run cannot separate the effects of the
two changes.

The archived table also added the estimated sampling variance to
a squared error that already contained sampling noise. The new
table calculates RMSE from the squared differences across seeds.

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
The [independent bounds](Asian.md) show how a tight
cluster of estimates can still miss the price. The mean of the first
16 shifted Sobol runs fell below the lower bound. The mean of
the next 512 fell inside the range.

### Historical projections

The [equal-time table](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/docs/artifacts/qmc_vs_prng_equal_time.csv)
does not measure pricing error against a reference. The [Python generator](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/scripts/qmc_vs_prng_equal_time.py#L106-L255)
calls the sample standard deviation across replicates `rmse`. That
measures dispersion across repetitions and leaves out bias.

The run used six replicates per path count. The generator estimated
time per path and imposed inverse square root scaling on both methods.
The ratios therefore repeat across the projected budgets for each payoff.
The [current Python script](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/scripts/qmc_vs_prng_equal_time.py)
keeps those columns for readers of the historical format.

### Measuring pricing error

In the [12-date calculation](Asian.md), doubling the number
of pseudorandom paths from 8,192 to 16,384 raised the sample
standard deviation from 0.0622 to 0.0633. Yet the upper bound
on root mean square error (RMSE) fell from 0.0718 to 0.0681.
The second mean was closer to the option price.

To produce the chart and measurements with the default seed
of 4242, install the [report dependencies](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/requirements-artifacts.txt)
and run this from the source directory. It writes to a new
temporary directory and prints the paths.

```sh
(
  set -e
  cd scripts
  t=${TMPDIR:-/tmp}
  d=$(mktemp -d "$t/run.XXXXXX")
  m=$d/run.json
  QUANT_MANIFEST_PATH=$m \
  python \
  qmc_vs_prng_equal_time.py \
    --csv "$d/prices.csv" \
    --output "$d/prices.png"
)
```

Each point covers 12 runs. The Python script uses SciPy's
scrambled Sobol sequence. The 64-date C++ example uses digital
shifts. The chart compares individual runs with the Black–Scholes
price for the European call and shows the upper RMSE bound for the
Asian call. The lower panels show mean elapsed time per run,
including the work of generating each set of draws. Neither timer
includes the independent calculation.

If every run returns the same wrong price, the sample standard
deviation is zero. The RMSE is the absolute pricing error. In general,
the squared RMSE is the squared difference between the mean and
the reference plus `(n − 1) / n` times the sample variance of the
`n` runs.

For the Asian call the smallest possible RMSE uses the point in
the price range nearest the mean. This can be the mean itself.
The largest uses the farther endpoint. The companion file
`prices_measurements.csv` reports both.

- `sd_price` measures variation across the runs.
- `reference_low` and `reference_high` give the price bounds.
  `price_rmse_low` and `price_rmse_high` give the implied limits
  on the RMSE, in price units.
- For the European call the endpoints coincide. Only that call
  has a single `reference_price` and `price_rmse`.

### The earlier barrier benchmark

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
