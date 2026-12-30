# An independent price for an Asian call

This call pays the excess of the average stock price over the strike,
with a minimum payoff of zero. For the 64 dates in the
[C++ benchmark](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/benchmarks/bench_mc.cpp),
a calculation without simulated paths puts the price between
**5.112449 and 5.112499**. The first 16 shifted Sobol runs gave
a mean of 5.112217. Even adding two estimated standard errors left
it below the lower bound.

![Even the upper end of the interval for the first 16 runs fell below the price range. The mean of the next 512 runs fell inside it. Bars extend two estimated standard errors on either side of each mean.](images/asian-prices.svg)

The difference is a small fraction of a cent on a 100-dollar stock.
It matters when judging the simulation. The standard error (SE)
measures how much the mean can vary from one set of runs to another.
The green band comes from the option payoff and the distribution
of stock prices. Its width depends on how finely the calculation
groups those prices.

## The observation dates

Spot and strike are both 100. The stock follows geometric Brownian
motion with 20% annual volatility, a continuously compounded rate of
2% and no dividends. The first observation comes one step from today.
The last is one year from today, at expiry.

| Closes in the average | Price range |
| ---: | ---: |
| 12 | 5.378074 to 5.378111 |
| 64 | 5.112449 to 5.112499 |

The [Python comparison](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/scripts/qmc_vs_prng_equal_time.py)
uses 12 dates. The C++ benchmark uses 64. To see why the dates
matter, add today's price as a 65th observation. Since it equals
the strike, this multiplies the payoff on every path by 64/65.
It cuts the price by about **0.079**. No increase in the number
of simulated paths can correct a change in contract.

The table rounds the lower endpoints down and the upper ones up.
The inequalities below hold in exact arithmetic. The calculation
uses floating-point probabilities and sums.

## Repeat the comparison

From the [source checkout](https://github.com/MateoBodon/quant-pricer-cpp#run-the-corrected-source),
use an environment with the
[Python dependencies](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/requirements-artifacts.txt).
To calculate the two ranges alone, run

```sh
python \
  scripts/asian_bounds.py
python \
  scripts/asian_bounds.py \
  --fixings 64 \
  --resolution 2048
```

The [native example](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/benchmarks/asian_samples.cpp)
uses the benchmark's 4,096 antithetic pairs per run and its
geometric control. Each pair combines a sequence of normal draws
with its negative. The control subtracts the payoff on a geometric
average and adds back its known price. Both methods use the same
dates and the same adjustments.

```sh
cmake -S . -B build \
  -DCMAKE_BUILD_TYPE=Release
cmake --build build \
  --target asian_samples
build/asian_samples \
  --repeat |
  python \
    scripts/asian_bounds.py \
    --native
```

Each Sobol run uses a different digital shift. The pseudorandom
normal draws can differ across C++ standard libraries. The first
16 seeds match the benchmark. The initial miss prompted
a second check. The `--repeat` flag adds seeds 17 through 528 in
32 groups of 16. Omit it for the original runs alone.

For each group, take the mean plus and minus two estimated standard
errors. With shifted Sobol points, 28 of the 32 intervals contained
the entire calculated range. Three overlapped part of it and one
missed it. With pseudorandom draws, 30 contained it and two missed.
These counts describe one contract and one set of seeds. A miss on
the first group alone gives little reason to suspect persistent bias.

## From a path to a sum

Let `R` be the stock price at the end of one step divided by its
price at the beginning. Each step has a fresh independent multiplier
with the same lognormal distribution.

Divide every observed price by the initial spot. With two dates
the sum is `R₁ + R₁ R₂`. Exchanging the two multipliers leaves the
distribution unchanged and gives `R₂ (1 + R₁)`. The same reversal
works for any number of dates. Starting at zero, repeat

```text
X ← (1 + X) R
```

After `n` steps, `X` has the distribution of the normalized sum.
This identity concerns the final sum. The intermediate states do
not reproduce the stock's path. For this at-the-money call, take
the positive part of `X − n`, multiply by `100/n` and discount the
expected payoff by `exp(−0.02)`.

## Keeping both bounds

For any fixed sequence of future multipliers the final sum is a
positive affine function of the current sum. The call payoff is
therefore increasing and convex in the current sum. Taking the
expectation preserves both properties.

At each step the [calculation](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/scripts/asian_bounds.py)
groups the new sums into intervals. It computes both the probability
of each interval and the expected sum contributed by that interval.

- **Lower bound.** Replace every sum in an interval by its conditional
  mean. Jensen's inequality says that this can only lower the expected
  continuation value.
- **Upper bound.** Split the mass between the two endpoints in the
  proportions that preserve the mean. The chord joining the two
  values of a convex function lies above the function.

The last interval extends to infinity. For the upper bound, keep
its mass at the left endpoint and account for the excess separately.
One extra unit at step `j` adds the product of the remaining
multipliers to the final sum. The call can gain at most that much.
Multiply the expected excess, including the bin probability, by
`exp(0.02 (n − j)/n)` and add it to the upper estimate before
scaling and discounting.

The two calculations proceed separately. Each replacement bounds
the exact continuation value on its own distribution. At the last
step a single lognormal integral gives the expected payoff at each
remaining node.

### Probabilities and first moments

Given the current sum `X`, the next sum is `exp(m + vZ)`,
where `Z` is standard normal. Each step lasts `1/n` years,
so `v = 0.20/√n`. Here the interest rate equals half the
squared volatility and there are no dividends. The log return
therefore has zero drift, giving `m = log(1 + X)`.

At a positive cut `k`, put
`d = (log k − m)/v` and let `Φ` denote the standard normal CDF.
The probability below the cut is `Φ(d)`. The first moment below it
is `exp(m + v²/2) Φ(d − v)`, obtained by completing the square
in the normal density. Differences across successive cuts give
the bin totals. In the upper tail the implementation uses survival
probabilities to avoid subtracting two numbers close to one.

Resolution 1,024 puts 1,023 cuts at quantiles of a reference
lognormal distribution and adds two more in the tails. This gives
1,026 bins. The reference distribution guides the spacing only.
Doubling the resolution in the 64-date calculation reduced the
gap from 0.0001963 to 0.0000491.

The reversed sum follows the recursion in
[Fusai, Marazzina and Marena, section 3.2](https://doi.org/10.1137/09076115X).
[Jourdain and Pagès](https://arxiv.org/abs/1910.00799) discuss how
finite approximations can preserve inequalities for convex payoffs.
