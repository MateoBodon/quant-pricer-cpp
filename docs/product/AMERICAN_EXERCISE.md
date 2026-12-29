# Early exercise in a tree, a simulation and a grid

<a name="what-is-one-extra-exercise-date-worth"></a>

An American put gives its holder a choice at each exercise date.
The value of waiting depends on the choices still available. A
two-step tree makes the difference visible.

Take a put with strike 125. The stock starts at 100 and either halves
or doubles each year. It pays no dividends. A dollar grows to 1.25 in
a year. The put expires in two years.

The risk-neutral probability of an up move is
`(1.25 − 0.5) / (2 − 0.5) = ½`. Discounting for a year gives each
branch a weight of `0.5 / 1.25 = 0.4`. At expiry the possible stock
prices are 25, 100 and 400. The put pays 100, 25 and 0 respectively.

Work back to the decision after one year.

- At **50**, exercise for **75**. Waiting is worth only
  `0.4 × (100 + 25) = 50`.
- At **200**, wait. Exercise pays zero, but the stock could fall to
  100 next year. Waiting is worth `0.4 × (25 + 0) = 10`.

Today the holder can exercise for 25. Committing to hold to expiry
is worth `0.4 × (50 + 10) = 24`. Keeping the right to decide next
year is worth **0.4 × (75 + 10) = 34**.

The extra date adds **9** relative to the better of the two endpoint
choices. The premium over a European put is **10** because the European
holder must wait until expiry.

## Run the checks

After the [source installation](../../README.md), run the
[worked example](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/python/examples/check_american_exercise.py).

```sh
python -IB python/examples/check_american_exercise.py
```

The first line gives 34 for early exercise and 24 for expiry alone.
For an independent route through the command line, use `ln(1.25)`
for the continuously compounded rate and `ln(2)` for volatility.
The final two numbers are the number of years and the number of steps.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DQUANT_ENABLE_OPENMP=OFF
cmake --build build --target quant_cli -j 1
build/quant_cli american binomial put 100 125 0.22314355131420976 0 \
  0.6931471805599453 2 2 --json
```

The binomial tree and least-squares Monte Carlo (LSMC) allow exercise
today and on N equally spaced dates through expiry for N steps. The
simulation uses lognormal moves. Its price need not equal the two-step
tree value. At zero volatility all three solvers check the permitted
dates directly.

<a name="which-decision-does-lsmc-value"></a>

## The exercise rule in Monte Carlo

The [backward regression](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/src/american.cpp)
estimates the value of waiting from discounted future payments.
Suppose a path is due to exercise next year. That payment is part of
what waiting today might deliver. An earlier version dropped some
such paths from the fit and skipped the initial exercise decision.
The current fit keeps every eligible path and lets an earlier exercise
replace a later one.

At inception the rule exercises only when the immediate payoff exceeds
`diagnostics.training_continuation`. The solver fixes that decision
before evaluating the rule on fresh paths. `diagnostics.wait_value`
estimates the alternative of waiting today and following the same
rule thereafter.

**A decision that needs no simulation.** Drop the initial spot to 20.
Exercising pays 105. A put cannot pay more than 125, and the earliest
future date is a year away. Waiting is worth at most `125 / 1.25 = 100`.
The rule takes 105 with zero sampling error. At spot 125 the immediate
payoff is zero. The rule waits even if the training estimate ties it.

**Interpreting uncertainty.** `std_error` describes sampling noise
conditional on the fitted rule. It excludes error from training,
approximation and spacing the exercise dates. A poor rule or sampling
noise can put the estimate below today's payoff even though the
optimal value cannot be lower. Flooring the estimate at today's payoff
would bias the reported policy value upward.

**Counting paths.** `num_paths` counts independent units in each of
training and evaluation. Stochastic runs require at least two. With
antithetics, 128 units produce 256 individual stops in `exercise_counts`
from date zero through expiry. The standard error when waiting uses
128 pair averages. C++ and Python pair paths by default. The CLI leaves
pairing off. A fixed seed can produce different normal draws across
C++ standard libraries.

**Diagnosing the fit.** Inspect `fit_status` for dates 1 through N − 1.
The rule waits if too few paths qualify or the cubic fit is singular or
ill-conditioned. An unavailable condition number appears as `None` in
Python and `null` in JSON.

<a name="what-does-convergence-tell-us"></a>

## Grid convergence and price error

For a call on a stock paying no dividends, the European value with τ
years left is at least `max(0, S − K exp(−rτ))`. At nonnegative rates
this covers immediate exercise on every date. The American holder can
wait until expiry without giving up value. The European formula therefore
provides an independent check on the grid price.

The example uses projected successive over-relaxation (PSOR) for
a one-year call at spot 95, strike 100, rate 5% and volatility 1%.
The European value is **0.320935**. The time grid has 80 steps.
Each error below is the PSOR price minus the European value, calculated
before rounding.

| Nodes | PSOR price (error) |
| ---: | ---: |
| 81 | 0.419229 (+0.098294) |
| 161 | 0.343955 (+0.023020) |
| 321 | 0.327183 (+0.006249) |

All three grids meet a residual tolerance of 10⁻⁸. The coarsest
still prices the call about 31% too high. `max_residual` measures how
closely the solution satisfies the grid equations across all time
steps. To judge price accuracy, vary the spacing, time steps, domain
width and boundary conditions.

The example uses a log grid, a Neumann upper boundary and
`PsorParams.stretch = 2`. Set these explicitly when comparing
interfaces. The American solver reads the stretch from `PsorParams`
independently of `grid.stretch`.

If a step misses the tolerance, use the last iterate only to diagnose
the failure.

- In [C++](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/include/quant/american.hpp),
  `checked_price()` throws. The raw `price` field holds the last iterate.
- In [Python](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/python/pybind_module.cpp),
  reading `.price` raises `RuntimeError`. You can still inspect
  `.last_iterate` and the diagnostics.
- The [CLI](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/src/main.cpp)
  returns a nonzero exit code. JSON includes `"price": null`,
  `last_iterate` and `unconverged_steps`. Text mode shows an error
  and no price.
