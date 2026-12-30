# Numerical checks for option prices

<a name="checking-a-price-a-hedge-and-an-exercise-rule"></a>

Start with a property the contract must satisfy. A call that pays
nothing once it hits a barrier gives a particularly useful test.
An earlier Monte Carlo adjustment turned that call into a put on
every surviving path. A small standard error made the wrong answer
look precise.

The tests below use exact payoffs, analytic prices and independent
calculations. Each catches a different kind of error.

## Reproduce the checks

[Install the current source](../README.md) and run these commands
from the checkout in the same environment.

```sh
python -IB tests/test_zero_volatility_fast.py
python -IB tests/test_fractional_vega.py -v
python -IB tests/test_python_american_fast.py -v
python -IB python/examples/check_american_exercise.py
```

The first two compare sensitivities with changes in value. The last
two check exercise decisions, sampling errors and the equations
solved on a grid. The barrier example below uses the same extension.

<a name="what-would-expose-a-wrong-hedge"></a>

## Price changes and sensitivities

An option price can pass a test while its hedge fails. At zero
volatility the stock finishes at the forward in the model. On either
side of the exercise boundary the price is linear in spot. For a move
that stays on one side, delta times the move must equal the change
in value. At the boundary the two slopes differ. The
[zero-volatility guide](product/DETERMINISTIC_GREEKS.md) gives the
limits and the API conventions.

At positive volatility, compare [vega](product/FRACTIONAL_VEGA.md)
with a centered difference of signed position value. Also calculate
vega separately from the input maturity. A shared rounding error can
make the first comparison pass. The [original QuantLib comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/artifacts/portfolio_risk_quantlib_parity_v1.json)
used positive volatility and whole days. It could not reveal either
the zero-volatility error or a loss of fractional time.

<a name="which-exercise-dates-are-available"></a>

## Exercise dates and stopping rules

In the [two-step put](product/AMERICAN_EXERCISE.md), a fall in the stock
after one year leaves a choice between exercising for 75 and waiting
for a payoff worth 50 at that date. Work backward from expiry and check
the action at each node. At inception the rule must also allow immediate
exercise.

In least-squares Monte Carlo, waiting can lead to exercise at any
later date. The [older implementation](https://github.com/MateoBodon/quant-pricer-cpp/blob/c32ad09be0906a376c9b5682347fe0872944209c/src/american.cpp#L506-L612)
dropped paths scheduled to exercise later from an earlier fit. The
current solver keeps eligible paths, decides whether to exercise
immediately and values the chosen rule on fresh paths.

The reported standard error measures sampling noise given the fitted
rule. With antithetic sampling, the independent unit is the pair
average. Even a precise estimate can fall short of today's payoff
when the fitted rule makes poor exercise decisions.

<a name="what-did-the-grid-solve"></a>

## Grid resolution and solver tolerance

A call on a stock paying no dividends can wait until expiry when
rates are nonnegative. The European price gives an independent check
on the American solver. In the [worked example](product/AMERICAN_EXERCISE.md),
projected successive over-relaxation meets a residual tolerance of
`1e-8` on an 81-node grid. Its price of 0.419229 exceeds the European
value of 0.320935 by about 31%.

A small residual checks the equations on the chosen grid. To assess
price accuracy, refine space and time, then vary the domain and
boundary conditions. If a step misses the tolerance, use
`checked_price()` in C++ to reject the last iterate. Python raises on
`.price` and the CLI exits with an error.

## Read the Monte Carlo output

For a European call the simulator differentiates each path to estimate
delta. For positive volatility it weights the discounted payoff by
the derivative of the log density to estimate vega. It combines both
methods for mixed gamma. The CLI retains the name `gamma_pathwise`
in JSON. Python calls the same estimate `gamma_mixed`. The
[estimator notes](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/Greeks.md)
give the formulas and time conventions.

The normal intervals rely on a representative sample. A zero sample
variance can mean that no path exercised. For example, set strike 150
and spot 100, volatility 20%, maturity one year and both rates to zero.
With the stock control off, 16 antithetic pairs at counter seed 17
all expire worthless. The price and standard error both read zero,
though the analytic call is worth 0.192475.

## Related native tests

After [building the native tests](../README.md), run

```sh
build/unit_tests --gtest_filter='PDE.*:Barrier.*:BarrierMC.*:MonteCarloFast.*'
```

The [finite-difference tests](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/tests/test_pde.cpp)
check grids, boundaries and starting steps. A [barrier parity test](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/tests/test_barrier.cpp)
adds a down-and-in call to a matching down-and-out call with no rebate.
Each path pays exactly one vanilla payoff across the two contracts.
Their prices must therefore sum to the vanilla call price.

## Barrier rebates and grid resolution

Consider an up-and-out call with spot 100, strike 120 and barrier
119.5. Even at expiry the stock cannot finish above the strike
without knocking out the call. All its value comes from a rebate
of one unit paid at the first hit.

With a 5% interest rate, no dividends, 0.5% volatility and 3.56 years
remaining, the analytic rebate is **0.423647** and the first-hit
integral gives a gamma of **−0.002322**. On the 801-node grid the
price is close, but the estimated gamma still has the wrong sign.

| Nodes | Price | Gamma |
| ---: | ---: | ---: |
| 801 | 0.4224 | +0.0020 |
| 1,601 | 0.4233 | −0.0012 |
| 3,201 | 0.4236 | −0.0021 |
| 6,401 | 0.4236 | −0.0023 |

The stock drifts close to the barrier with very little dispersion.
A small change in spot can move many first hits across the expiry
date. Refine both space and time before using the curvature. Check
the distance to the far boundary separately. This comparison keeps
the lower edge at 25 and uses one fewer time step than log spot nodes.

```sh
build/quant_cli barrier bs call up out 100 120 119.5 1 .05 0 .005 3.56
for n in 801 1601 3201 6401; do
  build/quant_cli barrier pde call up out 100 120 119.5 1 .05 0 .005 3.56 \
    "$n" "$((n - 1))" 4 --json
done
```

The [integral check](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/tests/test_python_barrier_fast.py)
discounts a payment at each possible first-hit time, then integrates
up to expiry. It also differentiates that density with the barrier
held fixed. The [paired puts](product/BARRIER_PUT.md) give a second
check in which the hedge changes direction after a hit.

## Knock-out calls and the stock control

Consider a one-year down-and-out call. Spot and strike are both 100,
the lower barrier is 95, volatility is 20% and the interest rate,
dividend yield and rebate are all zero. Once the stock hits 95 the
option pays nothing. Otherwise it pays `max(S_T − 100, 0)` at expiry.

A control variate adjusts a simulated payoff by a quantity with known
mean. Here the terminal stock has mean 100, so the adjustment
`100 − S_T` averages to zero over all paths. The
[earlier code](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/src/mc_barrier.cpp#L189-L203)
returned immediately on a hit and applied the adjustment only to the
paths that survived. The survivors' terminal prices have a different
distribution. On each survivor the adjusted payoff was

```text
  max(S_T − 100, 0)
  + 100 − S_T
= max(100 − S_T, 0)
```

That is the payoff of a down-and-out **put**. The analytic prices
are about 4.0988 for the call and 0.0110 for the put. More paths
would make the simulation estimate the wrong quantity more precisely.

**Current source.** The barrier engine ignores `control_variate` for
knock-ins and knock-outs. The CLI warns if passed `--cv`. Vanilla
Monte Carlo still supports the control.

**Earlier builds.** At revision `998539ea` the C++ and Python parameter
objects enabled the control by default. Set `control_variate` to
false and omit `--cv` in the barrier CLI. Reprice old knock-out results
if that control was enabled.

To check the distinction, replay the same paths with the default and
with the control disabled.

```python
import pyquant_pricer as qp

p = qp.McParams()
p.spot = p.strike = 100
p.rate = p.dividend = 0
p.vol, p.time = .2, 1
p.num_steps, p.num_paths = 1, 8192
p.antithetic, p.seed = True, 17

b = qp.BarrierSpec()
b.type, b.B, b.rebate = qp.BarrierType.DownOut, 95, 0

def price(side):
    return qp.barrier_mc(p, p.strike, side, b).estimate.value

default = price(qp.OptionType.Call)
p.control_variate = False
call = price(qp.OptionType.Call)
put = price(qp.OptionType.Put)
print(default, call, put)
assert default == call and call != put
```

A second check has an exact answer on every path. Take an up-and-out
call with the barrier at 110 and the strike at 115. Any path that could
finish in the money has already hit the barrier. With no rebate, the
price and sampling error must both be zero.

```sh
build/quant_cli barrier mc call up out 100 115 110 0 0.03 0.01 0.2 1 \
  2048 17 1 none none 4 --json --cv
```

The old CLI returned 5.75156 with `--cv` for this case. The current
CLI warns that the flag has no effect and returns zero.

The [older Monte Carlo test](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/tests/test_barrier.cpp#L30-L53)
already disabled the control. The archived [QuantLib comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/998539ea0b285ec104190634fac7ee3f84210f00/scripts/ql_parity.py#L175-L185)
used the finite-difference solver. Neither checked the default setting
on a simulated knock-out.

## Scheduled rates and barrier rebates

A contract that starts on its knock-in barrier must have the same
value as the underlying vanilla option. Let spot and strike both
equal 100. With one year left, zero volatility, no dividends and
a 5% rate, a call is worth `100 × (1 − exp(−0.05))`, or 4.87706.
The earlier solver returned zero when the scalar rate was zero
and the 5% rate came from a schedule.

A second check tests how far to discount a rebate. Set the rate to
2% for the first half year and 8% for the second. With four equal
steps and a barrier at 102, the stock starts below the barrier and
crosses it during the third step. At that step’s end the accumulated
rate is `0.02 × 0.5 + 0.08 × 0.25 = 0.03`. A rebate of 3 is worth
**2.91134** today. Discounting all the way to expiry gives 2.85369.

The [barrier tests](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/tests/test_barrier.cpp)
also vary dividends and volatility on a two-year knock-in. The
simulation uses the schedule at each step’s midpoint and settles
later knock-out rebates at the end of the crossing step.

<a name="sobol-sampling-and-the-first-path"></a>

## Sobol sampling and the first path

A one-year call on a stock worth 100 cannot be worth 6,927. Yet
that was the [earlier engine’s estimate](https://github.com/MateoBodon/quant-pricer-cpp/blob/99dd95b03d0c2062fcb86e4217ca16709b139a8e/src/mc.cpp)
at strike 100, with 20% volatility, no dividends and zero interest.
Almost the entire price came from the first pair of paths.

Reproduce the calculation on the current build with the stock control
off. The last two positional arguments select forward time order and
64 steps.

```sh
build/quant_cli mc 100 100 0 0 .2 1 \
    4096 17 1 sobol none 64 --no_cv --json
```

The corrected estimate is **7.98206**. Black–Scholes gives **7.96557**.
One Sobol run gives a price without a standard error. Its points depend
on one another, so the JSON uncertainty fields are `null`.

### The first pair

The [old sequence](https://github.com/MateoBodon/quant-pricer-cpp/blob/99dd95b03d0c2062fcb86e4217ca16709b139a8e/src/qmc/sobol.cpp)
started at the corner of the unit cube. The generator mapped every
coordinate of that point to 2⁻⁵⁴. Converting each coordinate to a
normal draw produced the same shock, about −8.29, on all 64 dates.
The antithetic path took the opposite shock every time.

Each step contributes 0.2 / √64 times its shock to the log return.
Together the 64 shocks on the rising path add about 13.27. The
falling path expires worthless. After discounting at zero and averaging
all 8,192 payoffs, that first pair alone contributes **6,919.04**.

A separate error duplicated the first two coordinates. Split the
unit square into quarters. The [first 4,096 points](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/tests/test_mc.cpp)
previously landed in just two quarters. With the
[Joe–Kuo directions](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/LICENSE.sobol)
each quarter gets 1,024 points. A fixed digital shift moves the
starting point away from the common corner without discarding a point.

### The order of the draws

For this call, only the stock at expiry matters. In forward order all
64 draws contribute to that value. A Brownian bridge samples the
endpoint first and uses the other draws to fill in the intervening
dates. Under constant volatility they cannot change the endpoint.
That makes this particular comparison favorable to the bridge.

```sh
python -IB python/examples/sobol_call.py
```

The [example](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/python/examples/sobol_call.py)
uses seeds 1 through 16 and 4,096 antithetic pairs per seed.
For each method, compare the 16 estimates with the analytic price
and take the root mean square error in price units.

- With independently shifted Sobol points, switching from forward
  order to a bridge reduced the error from **0.03543 to 0.00161**.
- With pseudorandom draws the error rose from 0.13430 to 0.14220.

The program also gives the mean of the 16 estimates and its standard
error. For shifted Sobol points with a bridge the mean was 7.96598
with a standard error of 0.00040.

Pass `--json` to inspect every estimate. For each seed we also priced
the option in one step using the same first draw. All 32 bridge
prices agreed with the corresponding one-step prices to 11 decimal
places. A barrier can be crossed between those endpoints, so the
same reduction to one draw would lose information.

<a name="heston-reference"></a>

## Heston prices and simulation error

A seven-day call at strike 106 should cost more than the same call
at 108 if the stock can finish above 106. The [earlier prices](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Results.html#heston-strike-check)
failed that test. To check the shape of a full curve and compare
each price with QuantLib, install the [current source](../README.md)
and run the following commands.

```sh
python -m pip install QuantLib==1.42.1
python -IB python/examples/check_heston.py
```

The first grid contains the 868 contracts used to diagnose the
integration error. The second changes the parameters, strikes and
dates and adds 273 contracts. Each contract has a call and a put.
The checker compares two QuantLib methods. If either fails or they
differ by more than 10⁻⁷ price units, it tries a cosine expansion.
Without an agreeing pair the comparison fails. Add `--json` to see
every price, exception and choice of reference.

There is a second way to catch a bad price even when two solvers
agree. Compare a call spread with the discounted difference in
strikes. That is the most it can be worth. The checker also tests
intrinsic and upper bounds, strike ordering, convexity and put–call
parity. It allows 10⁻⁸ for rounding in these tests.

### The size of a time step

A simulation adds two sources of error. Drawing more paths reduces
sampling noise. It cannot fix a poor approximation to the change in
variance over a time step. To examine both effects, build `quant_cli`
as in the [README](../README.md) and run the comparison from the
repository root.

```sh
python -m pip install -r requirements-artifacts.txt
python scripts/heston_qe_vs_analytic.py \
    --quant-cli build/quant_cli --full-truncation \
    --paths 8192 --seed 2025 --repeats 16 \
    --csv build/heston/runs.csv \
    --output build/heston/errors.png --skip-manifest
```

For each of three calls the [script](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/scripts/heston_qe_vs_analytic.py)
prices the same payoff on 8, 16, 32, 64 and 128 steps. Each run
uses 8,192 antithetic pairs. All three methods use seeds
2025 through 2040. The common draws make the comparisons paired.
Estimates on different grids can also be correlated.

- `runs.csv` gives the price, sampling error and implied volatility
  for each run. If a noisy price has no implied volatility, the price
  stays in the comparison and `iv_failure` gives the reason.
  `cli_warning` retains any warning from the simulator.
- `runs_summary.csv` gives the mean signed price error, its standard
  error across seeds and the square root of the mean squared error.
  It counts runs with warnings. The volatility summary requires
  a successful inversion for every run in the group.
- `errors.png` shows the direction of the pricing errors above their
  typical sizes. In the base case the root mean square error for
  QE-M rises from 0.0603 at 32 steps to 0.0664 at 64. A finer grid
  need not give a smaller measured error in a finite sample.

A warning that the simulation and integral disagree means their
distance exceeds both 0.001 price units and five estimated sampling
errors. Check the time grid and the reference price before increasing
the path count. A zero sample spread can also trigger a warning
when a rare payoff goes unobserved.

With a single seed the script reports the run’s own standard error
and leaves RMSE blank. For the [archived base comparison](https://mateobodon.github.io/quant-pricer-cpp/md_docs_2Results.html#heston-simulation),
use 80,000 pairs, 64 steps and seed 2025.

```sh
build/quant_cli heston 1.5 .04 .5 -.5 .04 \
    100 100 .01 0 1 80000 64 2025 \
    --mc --heston-qe --rng=counter --json
```

The [mathematical notes](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/docs/Heston.md)
derive the tail bound used in integration and explain why the QE
simulation can reject a time grid before drawing a path.
