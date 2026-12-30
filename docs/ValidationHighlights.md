# Reading the validation archive

<a name="validation-highlights-current-scriptsreproduce_allsh-bundle"></a>

The [archived summary](artifacts/metrics_summary.md) describes an earlier
run. A successful status there means the reporting step produced a
record. To evaluate the numerical claim, check the comparison and the
inputs in the linked table.

<a name="artifact-index"></a>

<a name="american-option-validation"></a>

<a name="pde-convergence"></a>

<a name="vanilla-cross-checks"></a>

<a name="highlights-at-a-glance"></a>

## Reference prices

- [European calls at four strikes](artifacts/tri_engine_agreement.csv)
  compare simulation and finite differences with Black–Scholes. The
  table includes sampling errors for the simulation.
- [Grid refinement](artifacts/pde_order_slope.csv) records price errors
  as space and time both change. The separate wall-time benchmark
  contains prices below a known lower bound.
- [QuantLib prices](artifacts/ql_parity/ql_parity.csv) cover one
  European call, one barrier call and one American put. The half-year
  contract uses slightly different maturities in the two implementations.

<a name="greeks-ci-aware"></a>

<a name="heston-qe"></a>

<a name="barrier-validation"></a>

<a name="sobol-vs-prng-equal-time"></a>

## Comparisons that need care

The archived equal-time Sobol table extrapolates price dispersion.
Its `rmse` columns omit bias. The [European call check](Validation.md#sobol-sampling-and-the-first-path)
compares individual estimates directly with the analytic price.
The archived Heston simulation lost positive variance draws and
counted sampling variance twice in the error estimate. For three
variance updates on the same seeds, use the [Heston comparison](Validation.md#heston-prices-and-simulation-error).
The old barrier benchmark requested a control that changes the payoff
on surviving paths.

The [results guide](Results.md) explains the evidence behind these
limits. For a new build, use the [numerical checks](Validation.md).
For the v0.4.0 portfolio measurements, use the
[benchmark definitions and raw timings](product/DERIVATIVES_SYSTEM_HUB.md).
