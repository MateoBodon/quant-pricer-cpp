# Heston calls across strikes and time steps

The lower strike now costs more. For a seven-day option at spot 100,
the [106 call](../../Results.md#heston-prices-across-strikes) costs
0.004485 and the 108 call costs 0.000202. The earlier prices were
0.000774 and 0.002076. The old fixed integration rule also missed
more than 40% of the price of a one-day call at the money in the
calm case.

The [C++ and Python solvers](../../Heston.md#the-fourier-price) subtract a
lognormal transform before integration. They check how well the
integral is resolved over the chosen frequency range and separately
bound the contribution beyond it. The second check matters most
for short expiries. The first version of the adaptive rule still
refused a 357-day contract at strike 135. Evaluating small exponential
differences directly and allocating part of the error allowance by
the integral of the kernel resolved it.

The installed library returned both prices for every contract
in the [reference comparison](../../../python/examples/check_heston.py).

| Contracts | Largest absolute difference in price | Contract at that difference |
| --- | ---: | --- |
| Original grid | 7.96 × 10⁻¹³ | Moderate, 750-day call at 110 |
| Additional grid | 1.74 × 10⁻¹³ | A, 1,095-day call at 109 |

These are the largest observed differences against the chosen
references at spot 100. The [checks](TESTS.md) describe how the
comparison handles a disagreement between reference methods.

## The effect of the variance update

The [earlier simulation](https://github.com/MateoBodon/quant-pricer-cpp/blob/2bc7c4f3be2d830a7a6443b155d2c1c8f9eb471c/src/heston.cpp)
could discard a positive variance draw. It also lacked the
conditional correction needed to preserve the expected stock price.
For a one-year call at spot and strike 100, correcting both parts
moved the 80,000-pair estimate from 8.81843 to 7.68500. The
analytic value was 7.68842. The run used 64 steps and seed 2025.

The first comparison used the repository's Euler rule, which sets
negative proposals to zero. A second comparison added
full truncation as a stronger baseline after the initial runs. It retains a negative state
and uses zero in the coefficients. All earlier estimates in the
paired comparison stayed the same.

For each seed, subtract the squared error of full truncation from
the squared error of QE-M. Negative values favor QE-M. At 64 steps
the mean difference over the 16 paired runs was smaller than its
standard error in the base case.

| Contract | Mean difference in squared price error | Standard error of the mean |
| --- | ---: | ---: |
| One year, base case | −0.000089 | 0.000715 |
| One year, larger variance shocks | −0.008735 | 0.003322 |
| Six months, lower initial variance | −0.016102 | 0.001833 |

The [price errors](../../Results.md#the-effect-of-a-negative-variance-step)
depend on the contract, grid and path count. The three cases change
several parameters at once. The comparison does not isolate the
effect of any single parameter.

The simulator flagged 182 of 240 clipped Euler runs and 81 of 240
full-truncation runs. Each warning concerned a discrepancy between
the simulated and integrated prices. None of the 240 QE-M runs
triggered that warning. Every estimate remains in the comparison.
The [commands](COMMANDS.md) reproduce the raw warnings, signed
errors and implied volatilities.

## Fits and reports to revisit

Reprice before interpreting an old fit. The [earlier Python
formula](https://github.com/MateoBodon/quant-pricer-cpp/blob/2bc7c4f3be2d830a7a6443b155d2c1c8f9eb471c/scripts/calibrate_heston.py)
returned about −240 million for the same one-year call.
The current C++ and Python routines both give 7.6884163001.
Rebuilding the pricing function cannot recover the parameters an
optimizer would have selected with the corrected prices.

The [calibration guide](../../../data/README.md) describes the
inputs, target price, loss and diagnostics. The tests use mathematical
inputs. No quote history was fitted. The old mixed PDF generator
called an unsupported CLI flag and allowed errors to pass silently.
Its replacement [plots rolling VaR](../../../scripts/report.py).
Use the separate calibration scripts for option fits.

The source changes leave the historical benchmark files, official
manifest and published wheels intact.
