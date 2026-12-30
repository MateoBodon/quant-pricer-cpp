# Numerical priorities for quant-pricer-cpp

<a name="quant-pricer-cpp--long-term-roadmap"></a>

A price can carry a small sampling error and still represent the
wrong payoff. The [knock-out example](docs/Validation.md#knock-out-calls-and-the-stock-control)
shows how that happened. The checks below would address the remaining
[known issues](project_state/KNOWN_ISSUES.md) before expanding coverage
to more contracts.

<a name="phase-1--numerical-robustness--tests"></a><a name="11-heston-qe--from-known-biased-to-under-control"></a><a name="12-branch-coverage-in-hard-code-paths"></a><a name="42-calibration-cli"></a>

## Heston prices and variance

The [pricing check](data/README.md#check-the-pricing-function-before-fitting-a-surface)
now agrees with an independent reference. A remaining question
is how much prices can move when two sets of parameters give a
similar fit. Hold out one expiry at a time and compare its prices
with those from a simpler volatility curve. A small error on
the fitted contracts provides no answer to that question.

The [variance comparison](docs/Results.md#the-effect-of-a-negative-variance-step)
shows how strongly the choice of Euler update can affect errors
at equal path counts. An equal-time comparison would also need to
measure the cost of sampling each variance law and checking the
grid. Keep those costs separate from the reference integration.

## Observation dates and control variates

The [Asian tests](tests/test_asian.cpp) check the single-date payoff
and a geometric control with seven observations. Both methods in
the [native benchmark](benchmarks/bench_mc.cpp) now price the same
64-fixing contract. The [independent bounds](docs/Asian.md)
now separate pricing error from variation across runs. Extending the
recursion to irregular dates requires reversing the order of the
time steps along with their return distributions.

A discrete lookback can miss an extreme between observations.
The [nested-grid check](tests/test_lookback.cpp) verifies that adding
dates to the same path can only raise the maximum or lower the
minimum. Pricing a continuously observed lookback requires a separate
treatment of the intervals between dates.

<a name="43-risk-analytics-demo"></a><a name="exception-statistics"></a>

## Short histories of loss forecasts

The [exact calculation](docs/Coverage.md) now counts the possible
breach sequences for up to 2,048 forecasts. At 99% confidence over
250 independent dates, the chi-square rule rejects a correct model
9.48% of the time at a nominal 5% level. The exact rule rejects
1.37%. Both use the same likelihood ratio.

The calculation assumes a fixed breach probability. To study a
model that estimates its threshold from a rolling window, specify
the return process and repeat the estimation at every step.
The distribution of the breach count can then change.

## Workload comparisons

Use the [archived scenario comparison](docs/product/DERIVATIVES_SYSTEM_HUB.md)
as a specification for aggregate output. Time the full matrix of
position changes separately. For risk, match the fields computed by
each method before comparing performance. Keep the generated
positions, source revision, build configuration, hardware, warm-up
and individual times with each result.

<a name="phase-2--wrds-optionmetrics-as-flagship"></a><a name="21-harden-wrds-pipeline"></a><a name="22-heston-vs-blackscholes-comparison"></a><a name="23-use-real-wrds-data-in-testsci-optin"></a>

A model calibration or hedge study on market data would require
permitted inputs, explicit valuation dates, a fixed holdout and a
record of rejected observations. The current [regression tables](data/regression/README.md)
come from model examples.

<a name="phase-0--housekeeping--baseline"></a><a name="01-document-current-state"></a><a name="02-confirm-coverage--ci-baselines"></a><a name="phase-3--developer-experience--documentation"></a><a name="31-readme-and-docs-highlights-section"></a><a name="32-results--wrds-docs-tightening"></a><a name="33-per-module-design-notes-optional"></a><a name="phase-4--stretch-numericalfeatures-optional-resume-candy"></a><a name="41-local-vol-or-sabr-stub"></a><a name="phase-5--automation--codex-integration"></a><a name="51-agentsmd--codex-profile"></a><a name="52-one-command-reproducible-runs"></a><a name="versioning"></a>

The [earlier roadmap](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/ROADMAP%20%281%29.md)
preserves the original proposals. The [changelog](CHANGELOG.md)
records implemented changes.
