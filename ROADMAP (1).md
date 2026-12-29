# Numerical priorities for quant-pricer-cpp

<a name="quant-pricer-cpp--long-term-roadmap"></a>

A price can carry a small sampling error and still represent the
wrong payoff. The [knock-out example](docs/Validation.md#knock-out-calls-and-the-stock-control)
shows how that happened. The checks below would address the remaining
[known issues](project_state/KNOWN_ISSUES.md) before expanding coverage
to more contracts.

<a name="phase-1--numerical-robustness--tests"></a><a name="11-heston-qe--from-known-biased-to-under-control"></a><a name="12-branch-coverage-in-hard-code-paths"></a><a name="42-calibration-cli"></a>

## Heston prices and variance

The standalone calibration routine can return a negative call price
with fixed parameters. A useful first test is the
[one-year call](data/README.md#check-the-pricing-function-before-fitting-a-surface).
Check the lower and upper bounds before attempting to recover an
implied volatility. Compare the characteristic function and the two
probability integrals with independent evaluations. A fit that leaves
the parameter bounds should fail even if the optimizer stops normally.

The [variance simulation](docs/Results.md#reading-the-archived-calculations)
needs a separate test. Compare the simulated one-step distribution
with the target probability of zero, mean and variance on both sides
of the branch threshold. Then check the terminal price against the
analytic integral over several time grids. Report the dispersion over
independent runs so that time-step error and sampling noise can be
distinguished.

## Observation dates and control variates

For an Asian call with a single observation at expiry, both averaging
rules reduce to the same European payoff. At multiple dates the
arithmetic average is at least the geometric average on every path.
Together these properties check the payoff and the observation
schedule. Test the geometric control against that same schedule before
measuring any reduction in variance.

A discrete lookback can miss an extreme between observations. On a
single path, adding observation dates can only raise the sampled
maximum or lower the sampled minimum. Use nested grids to verify this
ordering. Check the exact normal draws in an antithetic pair too.

<a name="43-risk-analytics-demo"></a>

## Exception statistics

For a 95% confidence level, five exceptions in 100 observations give
a frequency likelihood ratio statistic of zero. The independence
statistic requires its own check. Count transitions between adjacent
observations and evaluate the two likelihoods directly. Include
sequences with no exceptions and with no transitions from one state.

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
