# What is one extra exercise date worth?

A put pays **25** if exercised now. A commitment to wait until expiry
is worth **24** today. Let the holder decide again next year and the
value rises to **34**.

In this two-year binomial tree, the stock starts at 100 and halves or
doubles each year. The strike is 125. There are no dividends and a
dollar grows to 1.25 each year. The risk-neutral up probability is
(1.25 − 0.5) / (2 − 0.5) = ½. Each branch therefore has a present-value
weight of 0.5 / 1.25 = 0.4.

At expiry the possible stock prices are 25, 100 and 400. Their put
payments are 100, 25 and 0. Work back one year.

- If the stock falls to **50**, exercise for **75**. Waiting is worth
  only 0.4 × (100 + 25) = 50.
- If the stock rises to **200**, wait. Exercising pays 0 and waiting
  is worth 0.4 × (25 + 0) = **10**.

Waiting until expiry gives 0.4 × (50 + 10) = 24. Deciding next year
after seeing the stock gives 0.4 × (75 + 10) = 34. The extra date adds
**9** to the better of the two endpoint choices. The premium over
expiry alone is **10**.

## Run the checks

Use a fresh Python 3.12 environment, CMake and a C++20 compiler.
Start at the root of the checkout containing the
[example](https://github.com/MateoBodon/quant-pricer-cpp/blob/8b55b3e4f27e6aeac5667232a7e6b74dcc1c128b/python/examples/check_american_exercise.py) and its submodules.

```sh
python -m pip install .
python python/examples/check_american_exercise.py
```

The first line should give 34 and 24. To check the tree separately,
use ln(1.25) for the continuously compounded annual rate and ln(2) for
volatility. The last two arguments are years and steps.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DQUANT_ENABLE_OPENMP=OFF
cmake --build build --target quant_cli -j 1
./build/quant_cli american binomial put 100 125 0.22314355131420976 0 \
  0.6931471805599453 2 2 --json
```

With N steps, the tree and least-squares Monte Carlo (LSMC) allow
exercise today and on N equally spaced dates through expiry. LSMC uses
lognormal stock moves, so 34 is specific to the tree. At zero volatility
all three solvers check the permitted dates directly.

## Which decision does LSMC value?

The [backward fit](https://github.com/MateoBodon/quant-pricer-cpp/blob/8b55b3e4f27e6aeac5667232a7e6b74dcc1c128b/src/american.cpp) estimates the value of
waiting from discounted future payments. Dropping paths scheduled
to exercise later lets future decisions select today's sample. The
corrected fit keeps those paths whenever they qualify at the earlier
date. An earlier exercise can replace a later one.

At inception the rule exercises if the payoff strictly exceeds
`diagnostics.training_continuation`. The decision is fixed before the
rule is valued on a fresh set of paths. `diagnostics.wait_value` estimates
the alternative of waiting today and following the same later rule.

Change the spot to **20**. Exercise pays 105. A later payment cannot
exceed 125. The earliest future date is a year away, so waiting is
worth at most 125 / 1.25 = 100. The rule takes 105 with zero sampling
error. At spot **125** the immediate payoff is zero. The rule waits,
even if the training estimate ties it.

- The optimum covers immediate exercise. A poor rule or sampling noise
  can put the fresh estimate below that bound. Flooring the estimate
  would bias the reported policy value upward.
- `num_paths` counts units in **each** of training and evaluation.
  Stochastic runs require at least two. With antithetics, 128 units give
  256 individual stops in `exercise_counts`, from date zero to expiry.
  The standard error uses 128 pair averages when waiting. Python and
  C++ enable pairing by default. The CLI leaves it off.
- `std_error` measures sampling noise conditional on the fitted rule.
  It excludes uncertainty from training, approximation and the date
  grid. The example fixes the seed, but the normal draws can differ
  across C++ standard libraries.
- Check `fit_status` at dates 1 through N − 1. The rule waits if too few
  paths qualify or if the cubic fit is singular or ill-conditioned.
  Unavailable condition numbers appear as `None` in Python and `null`
  in JSON.

## What does convergence tell us?

For a call on a stock paying no dividends, the European value with τ
years left is at least max(0, S − K exp(−rτ)). At nonnegative rates this
covers immediate exercise at every date. Waiting to expiry is optimal.

The example uses this result to check projected successive
over-relaxation (PSOR). For a one-year call at spot 95, strike 100,
rate 5% and volatility 1%, the European value is **0.320935**. All three
grids use 80 time steps and differ in the number of spatial nodes.
Each error is the PSOR price minus the European value before rounding.

| Nodes | PSOR price (error) |
| ---: | ---: |
| 81 | 0.419229 (+0.098294) |
| 161 | 0.343955 (+0.023020) |
| 321 | 0.327183 (+0.006249) |

All three grids meet the residual tolerance of 10⁻⁸. The coarsest
still prices the call about 31% too high. `max_residual` records the worst remaining error in
the grid equations across all time steps. To assess price accuracy,
vary the spacing, time steps, domain width and boundary conditions.

The example uses a log grid, Neumann upper boundary and
`PsorParams.stretch = 2`. Set these explicitly when comparing interfaces.
The American solver reads the stretch from `PsorParams`, independently
of `grid.stretch`.

If any PSOR step misses the tolerance, the solver reports a failure.

- In [C++](https://github.com/MateoBodon/quant-pricer-cpp/blob/8b55b3e4f27e6aeac5667232a7e6b74dcc1c128b/include/quant/american.hpp),
  `checked_price()` throws. The raw `price` field holds the last iterate.
- In [Python](https://github.com/MateoBodon/quant-pricer-cpp/blob/8b55b3e4f27e6aeac5667232a7e6b74dcc1c128b/python/pybind_module.cpp),
  reading `.price` raises `RuntimeError`. You can still inspect
  `.last_iterate` and the diagnostics.
- The [CLI](https://github.com/MateoBodon/quant-pricer-cpp/blob/8b55b3e4f27e6aeac5667232a7e6b74dcc1c128b/src/main.cpp)
  returns a nonzero exit code. JSON includes `"price": null`,
  `last_iterate` and `unconverged_steps`. Text mode shows an error
  and no price.

Codex implemented and tested the exercise corrections.
