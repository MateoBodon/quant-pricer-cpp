# Independent checks and limits

The [commands](COMMANDS.md) give the build settings, inputs and
filters. These checks concern the numerical models. Historical market
studies and release artifacts were outside this run.

## Draws and estimates

- The unshifted first two coordinates previously put 2,048 of
  4,096 points in each of two quadrants and none in the other two.
  The repair gives 1,024 in every quadrant. After matching the index
  order, the first 4,096 points in 64 dimensions agreed with SciPy
  1.18.0 at 52-bit cell precision. An additional comparison checked
  all 64 direction columns in every dimension.
- The [call example](../../../python/examples/sobol_call.py) ran
  in forward and bridge order, with pseudorandom draws and with
  independent Sobol shifts. Each of the 32 bridge estimates matched
  a one-step calculation with the same first draw to within
  4 × 10⁻¹⁵. The calculation uses constant volatility.
- With PCG64 and seed 17, an earlier one-worker OpenMP build priced
  the runbook call at 7.63286 while the serial build gave 6.95295.
  The [same replay](../../RUNBOOK.md#timing-and-sampling-error)
  now gives 6.95295 on both. Serial and one-worker results matched
  for calls, sensitivities and a barrier option with seeds zero, 17
  and the largest unsigned 64-bit integer. Limiting four requested
  workers to one gave the same values. Two workers draw different
  streams by design. The first Windows CI run exceeded the requested
  cap. The CLI now applies the cap before setting the OpenMP team
  size. The regression checks both the request and the observed team.

## Checks that caught a wrong payoff

A one-fixing Asian call with spot 10¹⁶, strike 10¹⁶ + 2, zero
rates, one year left and volatility 10⁻¹⁷ returned −1 with zero
standard error during the review. The two prices are adjacent
floating-point numbers. Rounding their logarithms erased the gap.

The repaired control returns about 1.37 × 10⁻⁹¹. At the same spot
and strike and volatility 2 × 10⁻¹⁶ the call is worth 0.166631
and the put 2.166631. Five new regressions failed before the final
repair and passed afterward. They cover scalar and portfolio prices,
Asian calls, lookbacks and barriers.

Here is the independent reference calculation with mpmath. The
conversion from a Python float preserves the input actually passed
to the pricing functions.

```python
import mpmath as mp

mp.mp.dps = 90
def cdf(x):
    return mp.erfc(-x / mp.sqrt(2)) / 2

s, k = mp.mpf(1e16), mp.mpf(1e16 + 2)
for vol in (1e-17, 2e-16):
    v = mp.mpf(vol)
    d1 = mp.log(s / k) / v + v / 2
    d2 = d1 - v
    print(s * cdf(d1) - k * cdf(d2), k * cdf(-d2) - s * cdf(-d1))
```

The broader comparison used spot 1, 100, 10¹⁶ and 10¹⁰⁰ with
volatilities 10⁻¹⁷, 10⁻¹⁵, 10⁻¹⁰, 10⁻⁶ and 10⁻⁴.
Strikes included the adjacent prices and spot times `exp(z × vol)`
for zero and both signs of 1, 3, 5.9999, 6.0001, 14, 20, 32 and 38.
After removing duplicate inputs there were 318 contracts per side.
The largest relative difference among the 624 nonzero reference
prices was below 3.3 × 10⁻¹³. Twelve references rounded to zero.
This grid checks the small-width branch with zero carry and one year
to expiry.

The [gamma test](../../../tests/test_greeks_reliability_fast.py)
integrates the path weights against the normal density for two
contracts. All six estimates on the original diagnostic grid changed
by the missing term, minus the likelihood-ratio delta divided by spot.
The other estimators were unchanged.

## Risk, installation and reporting

- The Python tests compared expected shortfall with fractional
  observation weights in 28 cases. The coverage check evaluated
  every possible breach count in 100 days at three confidence levels.
  A separate [transition test](../../../tests/test_risk.cpp) uses a
  fixed order of breaches and computes the likelihood by hand.
- A C++ consumer linked against the installed library. A fresh Python
  environment loaded the installed wheel and ran the portfolio and
  exercise examples. Both installations include the direction-number
  notice. The wheel matched QuantLib on the existing grid of 60 positions
  and 72 scenario cells. The zero-volatility check covered 480 rows.
- The serial build skipped the counter generator’s thread comparison.
  The OpenMP build passed it. The longer Monte Carlo suite ran
  separately. The Heston engine was outside the numerical review.
- Short benchmark runs exercised the JSON counters, tables and plots.
  The [parser tests](../../../tests/test_benchmark_protocol_fast.py)
  reject mixed formats and missing measurements. No throughput or
  latency claim follows from these diagnostic timings.
- Documentation and data guards ran against the local file selection.
  The full repository requires its hosted checks.
