# Reading the archived calculations

The [results guide](../Results.md) compares model prices with analytic
controls and explains the limits of the older convergence and timing
tables. The original manifest and metrics summary record the paths in
use at the time. Four sample CSVs moved to [regression inputs](../../data/regression/README.md).
They contain model outputs, not observed option quotes.

For the v0.4.0 portfolio release, use these three receipts.

- [Numerical agreement](portfolio_risk_quantlib_parity_v1.json) records
  the QuantLib comparisons and numerical replay checks.
- [Workloads and timings](portfolio_risk_benchmark_v1.json) identifies
  the original host, contracts and units. The release figure uses
  these same measurements.
- [Package checks](portfolio_risk_release_v040.json) identifies the
  wheel and source distribution used in the release evaluation.

The later exercise and sensitivity corrections do not change those
historical measurements.
