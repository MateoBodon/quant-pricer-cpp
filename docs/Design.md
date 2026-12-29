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
and Greeks. It delegates expiry and zero volatility to the scalar
functions. For a scenario, it prices each contract again after applying
the same shock to the starting positions. It can accumulate a portfolio
total without storing the entire matrix of changes.

The [Python binding](../python/pybind_module.cpp) checks the input
columns and converts them to C++ vectors before releasing the Python
interpreter lock for the portfolio calculation. The
[portfolio guide](product/DERIVATIVES_SYSTEM_HUB.md) gives the array
shapes, units and storage costs.

<a name="monte-carlo-architecture"></a>

<a name="barrier-mc-crossing-correction"></a>

## Simulation and barrier crossings

For a European call the [Monte Carlo engine](../src/mc.cpp) can
simulate the terminal stock directly. Antithetic sampling averages
the payoffs from opposite normal draws before updating the running
statistics. With a single Sobol sequence the points are dependent.
To assess sampling error across randomized Sobol runs, use independently
randomized sequences and compare their separate estimates.

For a continuously monitored barrier, two safe endpoints can conceal
a crossing. The [barrier engine](../src/mc_barrier.cpp) first checks
both endpoints. Conditional on both being on the safe side, for
constant volatility over the step it uses the crossing probability

```text
p = exp(−2 log(B / S₀) log(B / S₁) / (σ² Δt))
```

Here `B` is the barrier and `S₀` and `S₁` are the stock prices at the
ends of the step. The engine compares a uniform draw with `p`. A step
with zero volatility needs only the endpoint check.

For scheduled inputs the engine takes the rate, dividend yield and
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

The [analytic implementation](../src/heston.cpp) integrates the
characteristic function for a European call and uses put–call parity
for a put. Use it for the European reference price. The experimental
quadratic-exponential simulation has a [variance update error](Results.md)
that can turn positive draws into zero.

The [standalone calibration script](../data/README.md) evaluates a
different pricing formula. It can return negative call prices even
before fitting a surface.

## Other simulation and backtest limits

For a fixed-strike Asian call, use arithmetic averaging with the
geometric control disabled. The observation dates must match the
control price. With one observation at expiry the arithmetic and
geometric averages are identical, so a control error can move every
sample by the same amount and leave the reported uncertainty near zero.

The [known issues](../project_state/KNOWN_ISSUES.md) describe the
unsupported Asian payoffs, the lookback observation grid and errors
in the exception tests for value at risk.
