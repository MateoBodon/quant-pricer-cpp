# A call worth 7.97 priced above 6,900

The first pair of paths accounted for 6,919.04 of the old 6,926.72
estimate. Every coordinate of the first Sobol point was the same.
The rising path therefore received the same extreme shock on all
64 dates. Separately, the first two coordinates were identical across
the unshifted sequence. Both errors matter even with a large sample.

The [one-year call](../../Validation.md#sobol-sampling-and-the-first-path)
now prices at 7.98206 with a fixed digital shift and 4,096 pairs.
The analytic price is 7.96557. Across 16 independent shifts, root
mean square error per run fell from 0.03543 to 0.00161 when a bridge
assigned the first dimension to the terminal stock. This contract
depends only on the terminal stock. A barrier depends on how the
stock got there.

## Observation dates and payoffs

With a single fixing at expiry the arithmetic and geometric averages
are identical. The geometric control should recover the European price
exactly. For the same call it gave 4.59637 with effectively no sampling
error. The corrected control uses the [discrete fixing dates](../../Design.md#asian-calls)
and gives 7.96557. The floating call uses the stock at expiry less the
selected average, floored at zero.

For a lookback, the second path in each pair now takes the opposite
shock on every date. The starting price and expiry both enter the
extrema. For a European call, an interest rate that changes halfway
through a step now enters the discount factor for the correct part
of that step. The barrier solver retains its own midpoint convention.

## Small moves and hedges

With 0.0001 years left and seed 17, the old finite difference returned
zero calendar theta and zero error for an at-the-money call. At spot
and strike 100, volatility 20% and both rates zero, the analytic theta
is about −398.94 per year. The [path derivative](../../Greeks.md#monte-carlo)
gave −361.24 with a standard error of 37.83 for 64 pairs and −399.86
with a standard error of 1.18 for 65,536 pairs.

The Python gamma diagnostic omitted a term in the derivative of the
likelihood score. On 80,000 paths for a half-year call with spot and strike
100, a 1.5% rate, 20% volatility and no dividend, the
estimate moved from 0.033930 to 0.028411. The analytic value was
0.027994. The [checks](TESTS.md) include a calculation that does
not rely on the random sample.

## Risk reports

One loss of 100 and 99 flat days give 99% expected shortfall of 100.
The previous calculation included an extra day and gave 50. The
[tail calculation](../../Design.md#expected-shortfall) now takes
exactly the requested probability mass. The [coverage tests](../../Design.md#var-coverage)
use a confidence level, a breach probability of one minus that level
and one count per adjacent pair.

Rebuild the Python extension before regenerating these reports.
The v0.4.0 wheels, archived plots, historical metrics and benchmark
records remain unchanged.
