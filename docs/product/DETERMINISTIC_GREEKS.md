# Why a call below strike has delta

A one-year European call has spot **98**, strike **100**, a 5% interest
rate, a 1% dividend yield and zero volatility. Raise spot to 99 and the
price rises by **0.990050**. The v0.4.0 release predicted no change.

| One call | v0.4.0 | Corrected source |
| --- | ---: | ---: |
| Price | 1.901941 | 1.901941 |
| Delta, per unit of spot | 0 | 0.990050 |
| Calendar theta, per year | +3.785898 | −3.785898 |

The price used the forward to decide exercise. Delta used spot. With
zero volatility the model gives just one terminal spot, the forward
`98 × exp(0.05 − 0.01) = 101.999456`. The call pays out. Today's price
is the difference between the discounted spot and strike legs, about
97.024884 and 95.122942.

## Three changes to the same call

- **Spot rises to 99.** The price reaches 2.891991. Delta predicts the
  change exactly because the whole move lies on the linear part of the
  price curve.
- **Spot falls to 95.** The move crosses the exercise boundary near
  96.08. Delta predicts a loss of 2.970150. Full repricing gives a loss
  of 1.901941, the entire initial price.
- **One day passes.** With spot held fixed and 364/365 years left, the
  price falls to 1.891568. Calendar theta measures the effect of elapsed
  time. The old code took the derivative with respect to time remaining,
  which has the opposite sign.

Try the [forward calculator](https://mateobodon.com/work/quant-pricer) or
open the offline example linked in the [README](../../README.md).
The page evaluates the formulas in JavaScript.
The tests below exercise the compiled library.

## Derive the sensitivities

Let `S` be spot, `K` strike, `T` years remaining, `r` the continuously
compounded rate and `q` the continuous dividend yield. For positive time
and zero volatility, write

```text
F = S exp((r − q)T)    terminal spot
A = S exp(−qT)         discounted spot leg
B = K exp(−rT)         discounted strike leg
```

The call price is the positive part of `A − B`. Its slope changes at
`F = K`, or equivalently at spot `K exp((q − r)T)`. Inside the exercise
region, differentiating the two legs gives the following per-unit values.

| Quantity | Call when F > K | Put when F < K |
| --- | ---: | ---: |
| Price | A − B | B − A |
| Delta | exp(−qT) | −exp(−qT) |
| Calendar theta | qA − rB | rB − qA |
| Rho, per unit change in r | TB | −TB |

On the unexercised side all entries are zero. Away from the boundary
both gamma and vega are zero. The [portfolio API](DERIVATIVES_SYSTEM_HUB.md)
returns unit price and scales value and Greeks by signed quantity.

**At the boundary** the code compares the computed forward and strike
for exact equality. Delta, theta and rho use the midpoint of the two
one-sided slopes. Gamma has no finite value at the bend and the API
reports zero by convention. A rounded strike can land on either side.

Vega at the boundary is a right derivative. For positive volatility
`σ` and equal discounted legs, call and put are both worth
`A × (2Φ(σ√T / 2) − 1)`, where `Φ` is the standard normal CDF.
The slope as volatility rises from zero is `A √(T / (2π))`.

**At expiry** intrinsic value takes precedence. In-the-money delta is
+1 for a call and −1 for a put, with half those values at a tie and
zero out of the money. The other Greeks return zero.

## Check all 480 positions

Follow the [README](../../README.md) to check out the tested revision
and install its Python extension. The public v0.4.0 wheels predate the
correction. From the repository root, run

```bash
python tests/test_zero_volatility_fast.py
```

The [cash-flow test](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/tests/test_zero_volatility_fast.py)
computes discounted payoffs with 70-digit decimal arithmetic. It uses
centered differences with step `1e-18` for spot, calendar time and rate.
The vega limit and gamma convention have separate checks. After conversion
to binary64, each absolute error must be at most
`1e-10 × max(1, abs(reference))`.

Two option types, two quantities, five spots, six rate and yield pairs
and four maturities give 480 rows. One or more failed columns count as
a single failed row.

| Rows with a mismatch | v0.4.0 | Corrected source |
| --- | ---: | ---: |
| Away from the boundary | 248 of 448 | 0 of 448 |
| Exact ties | 32 of 32 | 0 of 32 |

All prices passed in both builds. So did the original positive-volatility
QuantLib comparison. The targeted grid measures these cases only.
The [original results](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/RESULTS.md)
include the failures by column and the [comparison commands](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/COMMANDS.md)
identify the two builds.

## What the grid missed

The native regressions in `tests/test_black_scholes.cpp` exercise three
cases outside that grid. Run the native test command in the README.

**A tie with unequal rates.** All 32 grid ties have `S = K` and `r = q`,
so their calendar theta is zero. Set the strike of the opening call to
the computed forward, without rounding it for display. Call theta at
the tie is `(q − r)A / 2`, about −1.940498. The put has the opposite
sign. The test checks both signs of the rate spread.

**An intermediate product overflows.** At spot 100, strike `1e308`,
rate 2, yield zero and three years left, the first correction passed
the grid but returned NaN for the unexercised call's theta and rho.
It multiplied the strike by the rate or time before discounting. The
revised code returns zero immediately for the call. For the put it
first forms `B = 1e308 × exp(−6)`, then computes theta `2B` and rho `−3B`.

**Even discounted legs can overflow when multiplied by their rates.**
Take `S = 1e308`, `K = 9.5e307`, `r = 2`, `q = 1.99` and `T = 0.01`.
Both `qA` and `rB` exceed binary64 range. Their difference fits.
The call's calendar theta is about **8.841295 × 10³⁰⁶**.

For this case the code scales both rates down by the same power of two,
subtracts the products and restores the scale. Fused multiply-add recovers
the rounding error of the second product. When both discounts round to
one, `expm1` retains the small change from carry. The native test checks
five calls against 90-digit decimal references at a relative tolerance
of `1e-13`. It repeats each check for the equivalent put with spot and
strike exchanged and rate and yield exchanged.

Extreme forwards, discounts or final results can still exceed binary64
range. Subtracting nearly equal rounded legs can still cost precision.

A separate scalar put-delta correction evaluates the lower normal tail
directly at positive volatility. The portfolio path already did so.
For a different way a price check can miss an error, see
[fractional-day vega](FRACTIONAL_VEGA.md).

OpenAI Codex implemented the corrections, wrote and reviewed the tests,
ran the checks and prepared this guide. The published v0.4.0 timings
describe the earlier release.
