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
  max(S_T − 100, 0) + 100 − S_T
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
Each cell gives the root mean square error of the 16 estimates
relative to the analytic price, in price units.

| Sampling | Forward | Bridge |
| --- | ---: | ---: |
| Pseudorandom | 0.13430 | 0.14220 |
| Shifted Sobol | 0.03543 | 0.00161 |

The program also prints the mean of the 16 prices and the standard
error of that mean. With a bridge and independent shifts the mean
was 7.96598 with standard error 0.00040. Switching to a bridge
reduced the error for Sobol sampling. It gave no such improvement
for the pseudorandom draws.

Pass `--json` to inspect every estimate. For each seed we also priced
the option in one step using the same first draw. All 32 bridge
prices agreed with the corresponding one-step prices to 11 decimal
places. A barrier can be crossed between those endpoints, so the
same reduction to one draw would lose information.
