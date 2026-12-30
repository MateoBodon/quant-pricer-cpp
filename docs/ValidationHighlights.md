# Pricing errors in the January 2026 archive

<a name="validation-highlights-current-scriptsreproduce_allsh-bundle"></a>

The finite-difference grid priced each of four European calls
closer to Black–Scholes than the Monte Carlo simulation did. All four
simulation errors were less than half a reported standard error.

<a name="artifact-index"></a>
<a name="vanilla-cross-checks"></a>
<a name="highlights-at-a-glance"></a>

## Price errors by strike

The [model](artifacts/manifest.json) starts with a stock price of $100.
Both columns show absolute errors in **cents per share**. MC stands for
Monte Carlo.

| Strike ($) | MC | Grid |
| ---: | ---: | ---: |
| 85 | 0.050 | 0.030 |
| 95 | 0.753 | 0.047 |
| 105 | 0.755 | 0.055 |
| 115 | 0.081 | 0.059 |

At the $105 strike, Monte Carlo priced the call at 671.232 cents per
share. The Black–Scholes price was 670.477 cents. The gap of 0.755 cents
amounts to about 0.41 times the estimated standard error of 1.837 cents.
A different random seed could change which method comes closer.

The [original table](artifacts/tri_engine_agreement.csv) gives all
three prices and the simulation standard errors in dollars.

GitHub cuts off the first row of the [archived overview](artifacts/metrics_summary.md)
at `max`.
The [detailed comparison](artifacts/metrics_summary.md#tri-engine-agreement)
and [JSON record](artifacts/metrics_summary.json) preserve the two
maximum errors. The status `ok` means the reporting step produced
a record.

<a name="pde-convergence"></a>
<a name="american-option-validation"></a>

## Grid refinement and reference prices

The [refinement experiment](artifacts/pde_order_slope.csv) changed
both the number of price nodes and the number of time steps. Moving
from 101 nodes and 100 steps to 401 nodes and 400 steps reduced the
absolute error from 1.856 to 0.116 cents per share. The experiment
cannot separate the contributions of the two changes.

The error fell about fourfold at each step. The [original check](Results.md)
still failed because it compared the fitted slope of −2.012 with a
positive range of 1.5 to 2.5.

In a separate [timing run](artifacts/bench/bench_pde_walltime.csv),
all three prices fell below the call’s lower bound. Those timings cannot
establish how quickly the solver produces a correct price.

The [QuantLib comparison](artifacts/ql_parity/ql_parity.csv) covers one
European call, one barrier call and one American put. Its price gaps are
in cents. The two implementations use slightly different maturities for
the half-year contract.

<a name="greeks-ci-aware"></a>
<a name="heston-qe"></a>
<a name="barrier-validation"></a>
<a name="sobol-vs-prng-equal-time"></a>

## Limits of the earlier simulations

- **Sobol sampling.** The equal-time projection measures dispersion across
  runs. An error shared by all runs would not appear in that comparison.
  The [European call check](Validation.md#sobol-sampling-and-the-first-path)
  compares individual estimates with the formula price.
- **Heston simulation.** The old update lost positive variance draws.
  Its error estimate also counted sampling variance twice.
  The [revised comparison](Validation.md#heston-prices-and-simulation-error)
  tests three variance updates on the same seeds.
- **Barrier options.** Applying a control only to paths that avoided
  the barrier changed the payoff. The [results guide](Results.md)
  explains why the earlier price was so low.

For a new build, use the [numerical checks](Validation.md). For the
v0.4.0 portfolio measurements, use the
[benchmark definitions and raw timings](product/DERIVATIVES_SYSTEM_HUB.md).
