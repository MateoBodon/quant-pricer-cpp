# Pricing engines and their assumptions

<a name="quant-pricer-cpp-design-notes"></a>

<a name="module-layout"></a>

The payoff and exercise dates determine which comparisons make sense.
A European call has an analytic price under Black–Scholes. That makes
it useful for checking both a simulation and a finite-difference grid.
For a barrier option, a terminal price alone cannot tell you whether
the contract survived. For an American put, the holder must choose
when to stop.

<a name="pricing-engines"></a>

## European options and portfolios

The [scalar formulas](../src/black_scholes.cpp) handle expiry and
zero volatility before dividing by volatility or time. With time
remaining and no volatility, the forward determines which option pays.
The [sensitivity calculation](product/DETERMINISTIC_GREEKS.md) explains
what the library returns at the point where the slope changes.

The [portfolio engine](../src/portfolio.cpp) shares discount factors,
normal densities and distribution values across each option's price
and Greeks. At expiry or when volatility over the remaining term is
at most 0.0001, it calls the scalar functions. A scenario reprices each
position after the same shock. The engine can add the changes without
storing the entire matrix.

The [Python binding](../python/pybind_module.cpp) checks the input
columns and converts them to C++ vectors before releasing the Python
interpreter lock for the portfolio calculation. The
[portfolio guide](product/DERIVATIVES_SYSTEM_HUB.md) gives the array
shapes, units and storage costs.

### Small price changes near the strike

Round a terminal stock price to 100 before subtracting a strike of
100 and a small payoff disappears. The same problem occurs when the
two normal probabilities in the Black–Scholes formula round to the
same number. A simulation and its reference price can then agree on
zero even though the option has value.

At equal spot and strike, zero interest and no dividends, a one-year
call is worth `spot × erf(volatility / √8)`. This expression keeps
the time value even when a stock move is smaller than the spacing
between representable prices. The [scalar tests](../tests/test_black_scholes.cpp)
also move the strike one representable step and compare both calls
and puts with a high-precision calculation.

The [pricing functions](../src/lognormal.hpp) separate intrinsic value
from time value near the strike. They integrate the normal density over
the short interval between the two exercise thresholds. In the tail
they evaluate the difference of two Mills ratios together to retain
precision. The [Asian control](../src/asian.cpp) uses the same method
for a discrete geometric average.

<a name="monte-carlo-architecture"></a>

<a name="barrier-mc-crossing-correction"></a>

## Simulation and barrier crossings

For a European call the [Monte Carlo engine](../src/mc.cpp) integrates
the rate, dividend yield and variance over their piecewise-constant
schedules. A step can contain several changes. With equal initial
spot and strike, comparing a rounded terminal price to the strike
can lose the payoff at very low volatility. The engine uses the log
of their ratio to decide exercise and `expm1` near the boundary.

Antithetic sampling averages the payoffs from opposite shocks. An
input of 1,024 with this option enabled requests 1,024 pairs. Each
pair contributes one observation. The normal interval uses the
standard deviation of those observations divided by √1,024.
A single pair cannot supply a sample variance.

### Sobol points

A Sobol net spreads points across the unit cube. The [direction
numbers](../LICENSE.sobol) assign a different construction to each
dimension. A digital shift flips the same selected binary digits at
every point within a dimension. This keeps point counts balanced in
the aligned cells of a complete net. Choose a power of two for the
number of points.

- `sobol` uses one fixed shift. Changing the seed repeats the same
  price. Use it to reproduce a calculation.
- `sobol_scrambled` selects a digital shift from the seed. Use
  distinct positive seeds for repeated runs. Zero selects the default
  shift. This is a shift only, without further scrambling.
- For either choice the library reports a stochastic price from one
  net with unavailable uncertainty (`NaN` in C++ and Python, `null`
  in JSON). To estimate the error of a mean, divide the standard
  deviation of the separate prices by the square root of the run
  count. [The 64-step call](Validation.md#sobol-sampling-and-the-first-path)
  separates sampling variation from error against a known price.

The [independent check](../tests/check_sobol.py) compares all 64
coordinates with SciPy. The C++ generator indexes points in binary
order. The check converts the index to Gray order before comparing.
Only the upper 52 bits determine the cell. Its midpoint and the
antithetic complement both lie strictly inside (0, 1).

### Monitoring a barrier

For a continuously monitored barrier, two safe endpoints can conceal
a crossing. The [barrier engine](../src/mc_barrier.cpp) first checks
both endpoints. If neither touches the barrier `B`, the crossing
probability still depends on the distance from each stock price
(`S₀` and `S₁`) to the barrier. For constant volatility `σ` over a
step of length `Δt`, the engine calculates

```text
a = log(B / S₀)
b = log(B / S₁)
v = σ² Δt
p = exp(−2 a b / v)
```

The engine compares a uniform draw with `p`. A step
with zero volatility needs only the endpoint check.

For scheduled inputs the barrier engine takes the rate, dividend yield and
volatility at each step’s midpoint. Put changes on step boundaries
to represent the schedule exactly. An option already knocked in at
inception has the value of a vanilla option with those average rates
and the square root of the mean variance.

An initial knock-out pays its rebate immediately. A later knock-out
pays at the end of the crossing step. The discount factor includes
each rate up to that step. This approximates payment at the instant
of crossing. A knock-in that never activates pays its rebate at expiry.

The optional Brownian bridge ordering changes how the engine constructs
stock increments. It is separate from the crossing calculation. With
Sobol sampling, the barrier engine uses one dimension for the normal
draw and one for the crossing test per step. The 64-dimensional table
allows up to 32 steps.

The barrier solver ignores the terminal stock control. Applying it
only on surviving paths changes the expected payoff. The
[knock-out example](Validation.md#knock-out-calls-and-the-stock-control)
also shows how to run older versions safely.

<a name="boundary-conditions"></a>

<a name="grid-construction"></a>

## Finite differences

The [European solver](../src/pde.cpp) steps backward from the payoff
using Crank–Nicolson. The optional Rannacher start uses implicit Euler
steps near expiry to damp oscillations around the strike. The solver
builds a grid in spot or log spot. A positive `GridSpec::stretch`
concentrates nodes near the strike in the chosen coordinate.

The upper boundary can prescribe the value (Dirichlet) or slope
(Neumann). In the European solver, the slope option applies to log
grids. A spot grid uses a value boundary. Check convergence by changing
the domain as well as the spacing. A price can stabilize on a domain
that truncates too much of the payoff.

### Continuous barriers

An up-and-out call with a strike just below its barrier can have
a positive value even if every interior grid node has zero payoff.
The [barrier solver](../src/pde_barrier.cpp) places the barrier at
one end of a log spot grid. The other end is spot divided by the
domain multiplier for an upper barrier, or spot times the multiplier
for a lower barrier.

The default mesh keeps equal log spacing along the drift path and
widens the gaps in the tails. A narrower interval of surviving
payoffs takes priority. A cash rebate stays on the original mesh
because its value is independent of the strike. Set `concentrate`
to false for uniform log spacing. A positive `grid.stretch` selects
a grid centered on the strike instead.

The first two time intervals use implicit Euler half steps to damp
oscillations near a discontinuous payoff. The remaining steps use
Crank–Nicolson. The [price and both sensitivities](product/BARRIER_PUT.md)
come from a single local cubic in spot, with a one-sided stencil
next to a boundary. A three-node grid permits only a quadratic.

A knock-out pays its rebate at the first hit. A knock-in pays its
rebate at expiry only if the stock never hit the barrier. For the
knock-in, subtract a knock-out with an expiry payment on a hit from
the sum of the ordinary option and a guaranteed expiry payment.
With no rebate this reduces to ordinary in–out parity.

### A vanishing payoff interval

Suppose an up-and-out call has strike 109.99 and barrier 110.
The largest possible surviving payoff is less than a cent. Using
the unrestricted call value at the opposite edge of the grid can
violate even that bound.

There is a tighter check. Write `x = |log(S/B)|` for the starting
distance to the barrier, `h = |log(K/B)|` for the width of the
surviving interval, `v = σ√T` and `M = max(B,K)`. At a terminal log
distance `y` between zero and `h`,

- the payoff is at most `M(h − y)`,
- the Gaussian density is at most `φ(z)/v`, where `z` is the
  standardized distance from its mean to the nearest point in
  the interval, and
- the probability of surviving conditional on that endpoint is
  `1 − exp(−2xy/v²)`, at most `2xy/v²`.

Integrating the product gives the following upper bound for the
zero-rebate option. It also holds for a down-and-out put with
strike above its barrier.

**V ≤ exp(−rT) φ(z) x M (h/v)³ / 3**

This explains why cutting an already small gap by a factor of
100 can reduce the value by a factor near a million. The solver
uses the bound at the remote boundary. The
[analytic routine](../src/bs_barrier_rr.cpp) integrates the
reflected density directly on a short interval when `h ≤ v` and
`xh ≤ v²`. Subtracting the usual four terms there can erase the
entire price. The [regression tests](../tests/test_barrier.cpp)
cover both barrier directions and two domain sizes.

## Exercise before expiry

The [American solver](../src/american.cpp) offers three ways to value
the choice to exercise.

- A binomial tree compares exercise with the discounted value of the
  two successor nodes.
- Least-squares Monte Carlo learns a stopping rule on simulated paths
  and values the rule on fresh paths.
- Projected successive over-relaxation solves a grid problem with
  a lower bound equal to the exercise payoff. It reads the stretch
  from `PsorParams::stretch`, independently of `GridSpec::stretch`.

The [exercise guide](product/AMERICAN_EXERCISE.md) gives an exact
two-step tree and a call whose grid equations converge long before
the price is accurate.

## Heston pricing

Price a call with `heston_call_analytic` if the model parameters
are known. The [implementation](../src/heston.cpp) integrates a
correction to Black–Scholes. It checks the finite integration range
and bounds the tail separately. Put prices follow by discounted
put–call parity. Both prices can be useful even when a premium is
too close to intrinsic value to infer volatility.

For a [simulation](Validation.md#heston-prices-and-simulation-error),
the choice of variance update matters most near zero.

- `QE` uses Andersen’s quadratic-exponential rule with a martingale
  correction. It matches the first two conditional moments of
  variance and preserves the stock forward under continuous draws.
- `Euler` replaces each negative variance proposal with zero.
- `FullTruncation` keeps the proposal as the next state. In the
  variance drift and both diffusions, and in the log-stock drift,
  it uses the positive part of that state.

The [mathematical notes](Heston.md) explain what the sampling error
covers. A change in time step can shift the entire price distribution
even if individual estimates have narrow intervals. The
[comparison across strikes](Results.md#heston-prices-across-strikes)
also shows why the analytic reference needs its own check.

To estimate parameters from a single date of implied volatilities,
use the [calibration guide](../data/README.md). The optimizer can
fit several combinations of parameters almost equally well.

<a name="other-simulation-and-backtest-limits"></a>

## Asian calls

With one observation at expiry, a fixed-strike Asian call is a European
call. This gives a simple check on the price and its standard error.

```sh
build/quant_cli asian arith fixed \
  100 100 0 0 .2 1 64 1 17 --json
```

Spot and strike are both 100. With a year to expiry, 20% volatility
and no interest or dividends, the call is worth **7.96557**. The
default control gives that price on every path. Earlier builds returned
**4.59637** with a standard error near zero. A mistake in the control
price shifts all the samples together, so increasing the path count
cannot correct it.

The [Asian engine](../src/asian.cpp) observes the stock at the end of
each of `n` equal steps, including expiry and excluding the initial
spot. Set `arith` or `geom` to choose the arithmetic or geometric mean
`A`. A `fixed` call pays `max(A − K, 0)`. A `float` call pays
`max(S_T − A, 0)`, where `S_T` is the closing price at expiry. Pass
zero for the unused strike in the floating case.

For a fixed-strike arithmetic call, the engine subtracts the discounted
geometric payoff on the same path and adds its analytic price. Each
log return enters the geometric average once for each fixing still to
come. The first return contributes to all `n` fixings and the last to
just one. Under geometric Brownian motion the log of the geometric
mean relative to spot has the following moments. Here `r` is the
annual rate, `q` the dividend yield, `σ` the annual volatility and
`T` the time to expiry in years.

```text
a = (r−q−σ²/2) T
b = (n+1) / (2n)
c = (2n+1) / (3n)

mean = a b
var  = σ² T b c
```

The [seven-date check](../tests/test_asian.cpp) computes the variance
a second way, from the covariance of each pair of observation dates.
For the arithmetic average, the [price bounds](Asian.md)
use the distribution of the sum. That calculation is independent
of both the geometric control and the draws.

Use `--no_cv` to compare the unadjusted price on the same draws. The
CLI averages antithetic pairs, so `64` requests 64 pairs. One pair
cannot estimate sampling error. For Sobol points in C++, compare
independently randomized sequences.

On older builds only the fixed-strike arithmetic payoff with the
control disabled matches these conventions. Both settings used the
arithmetic mean and the floating payoff used the initial spot.

## Expected shortfall

Suppose a hundred daily outcomes include one loss of 100 and 99
flat days. The 99th percentile of loss is zero. The worst 1% of
the sample consists of the one day that lost 100. That makes 99%
expected shortfall **100**. Averaging the two worst days would give
50 and double the intended tail probability.

```python
import pyquant_pricer as qp

risk = qp.var_cvar_from_pnl([-100.0] + [0.0] * 99, 0.99)
print(risk.var, risk.cvar)  # 0.0 100.0
```

For confidence `alpha`, sort losses from smallest to largest. VaR is
observation `ceil(n × alpha)`, counting from one. Expected shortfall
averages the worst `n × (1 − alpha)` losses. If the tail spans 1.5
observations, give the worst loss full weight and the next loss half
weight, then divide by 1.5. The rule works even when several outcomes
tie at the threshold. It implements the [quantile integral in
Acerbi and Tasche, equation 3.3](https://arxiv.org/pdf/cond-mat/0104295#page=7)
with losses positive and `alpha` measured as confidence.

## VaR coverage

A 95% value-at-risk forecast allows a 5% chance of a loss beyond the
threshold. Pass `alpha=0.95` to [`kupiec_christoffersen`](../src/risk.cpp).
Supply at least two consecutive observations in time order, with `1`
for a breach and `0` otherwise. Confidence must lie strictly between
zero and one.

Five breaches in 100 forecasts match the target exactly. The Kupiec
frequency statistic is zero, whether the breaches occur together or
weeks apart. The Christoffersen independence test compares the chance
of a breach after a previous breach with the chance after a loss
within VaR.

For `0010110101` the nine adjacent pairs give these counts.

| Previous outcome | Next loss within VaR | Next loss above VaR |
| --- | ---: | ---: |
| Within VaR | 1 | 4 |
| Above VaR | 3 | 1 |

The breach rates are 4/5 and 1/4. Fitting one common rate gives 5/9.
Twice the difference in log likelihoods is **2.86260**. The
[coverage tests](../tests/test_risk.cpp) evaluate both likelihoods
directly. Frequency uses all observations and independence uses
adjacent pairs. The combined statistic adds the two.

The chi-square p-values are asymptotic. Sparse transitions can make
them unreliable. If every pair starts in the same state, the two
models fit equally well by construction. A zero statistic in that
case tells you nothing about independence.

The [exact calculation](Coverage.md) uses the same three statistics.
It fixes the observed breach count for the independence test. For
the other two, it allows both the count and the order to vary.
The combined statistic here uses all observations for frequency.
Conditioning that part on the first outcome would give a different
statistic.

Earlier builds treated `alpha` as the breach probability and overcounted
transitions. Recompute both tests from the original indicators using
the confidence level.

### Daily loss forecasts

The [report](../scripts/report.py) compares each loss with a forecast
made from the previous 250 returns. At 99% confidence the threshold is
2.32635 times their sample standard deviation, minus their mean. The
code uses the full normal quantile. A loss above the threshold counts
as a breach. A tie stays within the forecast.

Give the report one row per session, oldest first. Enter a 1% gain
as `0.01` in the `ret` column. Include a `date` column in `YYYY-MM-DD`
format to see the calendar dates on the chart. Check for missing
sessions before you run it. A list of dates alone cannot tell a
holiday from a gap in your data.

```sh
python scripts/report.py --returns-csv returns.csv \
    --alpha 0.99 --output-png build/var.png \
    --observations-csv build/daily.csv
```

The optional table starts at `session=250`, the 251st return in the
file. Each row gives the session index, date if supplied, return,
loss, forecast (`var`) and a `breach` flag. To verify a point, take the
250 rows **before** that session in the input file. Including the
day being tested lets a large loss change its own threshold.

The chart marks the breaches and gives the date of the largest
difference between loss and forecast when dates are available.
Install the current Python extension to include the coverage tests.
You can produce the chart and table without it.

To use the exact tests on the same forecasts, pass the file and
the confidence level used to generate it. The table does not
record confidence.

```sh
python3 scripts/coverage_exact.py --alpha 0.99 \
  --observations-csv build/daily.csv
```

For a dated series, add `--by-year` to see each calendar year
alongside the full period. The [euro study](Coverage.md) shows
how to interpret the difference between the frequency and
independence tests.

## Lookback observations

The [lookback simulation](../src/lookback.cpp) tracks highs and lows at
inception and at the grid dates. An extreme between dates can go
unseen. Each paired path now uses the opposite shocks and the same
drift. The [lookback tests](../tests/test_lookback.cpp) check both
members of the pair and the ordering of extrema as the same path is
observed more often. Bridge ordering changes how the grid values are
drawn. It does not supply the continuous maximum or minimum.
