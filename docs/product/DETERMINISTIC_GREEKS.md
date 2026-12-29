# Delta at zero volatility

<a name="why-a-call-below-strike-has-delta"></a>

A call can gain value while the stock still trades below the strike.
Consider a European call with one year left, a strike of 100 and
spot 98. The interest rate is 5%, the dividend yield is 1% and
volatility is zero.

Under Black–Scholes the terminal stock price is then known. It equals
the forward, `98 × exp(0.05 − 0.01) = 101.999456`. Discounting the
excess over the strike gives a call price of **1.901941**. The v0.4.0
release used this calculation for price but compared today's spot
with the strike when calculating delta. It returned zero instead of
**0.990050**.

## Three changes to the same call

![As spot falls from 98, the call price reaches zero at 96.08. Extending the slope at 98 would imply a negative price at 95.](https://mateobodon.github.io/quant-pricer-cpp/docs/images/forward-boundary.svg)

**Spot rises to 99.** The price reaches 2.891991. Multiplying delta by
the change in spot gives the exact gain because the price is linear
throughout the move.

**Spot falls to 95.** The move crosses the boundary near 96.08.
Delta predicts a loss of 2.970150. Repricing limits the loss to
1.901941, the entire initial cost of the call.

**One day passes.** With spot fixed and 364/365 years left, the
price falls to 1.891568. Calendar theta measures the effect of elapsed
time. The release differentiated with respect to time remaining and
reported +3.785898 per year. The corrected sign is negative.

[Compare the two calculations](https://mateobodon.github.io/quant-pricer-cpp/docs/images/zero-volatility.html)
for a call or put. The chart uses the formula below. Save the page
to run it offline. The [compiled checks](../../README.md) exercise
the C++ implementation.

## Derive the sensitivities

Let `S` denote spot, `K` strike, `T` years remaining, `r` the continuously
compounded rate and `q` the continuous dividend yield. For positive time
and zero volatility the terminal price is `F = S exp((r − q)T)`.
Write `D = exp(−qT)` for the dividend factor. Discounting the stock
and the strike separately gives `A = S D` and `B = K exp(−rT)`.

The call is worth `max(A − B, 0)` and the put `max(B − A, 0)`.
Each slope changes at `F = K`, or equivalently at spot `K exp((q − r)T)`.
Differentiate the two legs where the option pays. For a call this
requires `F > K` and for a put `F < K`.

| Per unit | Call | Put |
| --- | ---: | ---: |
| Price | A − B | B − A |
| Delta | D | −D |
| Theta | qA − rB | rB − qA |
| Rho | TB | −TB |

Theta is per elapsed year and rho per unit change in the rate. On the
unexercised side all entries are zero. Away from the boundary
both gamma and vega are zero. The [portfolio API](DERIVATIVES_SYSTEM_HUB.md)
returns unit price and scales value and Greeks by signed quantity.

**At the boundary.** The code tests the computed forward and strike
for exact equality. Delta, theta and rho use the midpoint of the two
one-sided slopes. Gamma has no finite value at the bend and the API
reports zero by convention. A rounded strike can land on either side.

Vega at the boundary is a right derivative. For positive volatility
`σ` and equal discounted legs, call and put are both worth
`A × (2Φ(σ√T / 2) − 1)`, where `Φ` is the standard normal CDF.
The slope as volatility rises from zero is `A √(T / (2π))`.

**At expiry.** Intrinsic value takes precedence. In-the-money delta is
+1 for a call and −1 for a put, with half those values at a tie and
zero out of the money. The other Greeks return zero.

<a name="check-all-480-positions"></a>

## A cash-flow check against the release

[Build the Python extension](../../README.md) from source. The public
v0.4.0 wheels predate this correction. From the repository root, run

```bash
python -IB tests/test_zero_volatility_fast.py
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

Every price agreed with the reference in both builds. The v0.4.0
sensitivities disagreed on 248 of the 448 rows away from the boundary
and all 32 ties. The corrected source matched on the same grid.

The original QuantLib comparison used positive volatility, so it never
entered this part of the code.
The [original results](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/RESULTS.md)
include the failures by column and the [comparison commands](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/COMMANDS.md)
identify the two builds.

<a name="what-the-grid-missed"></a>

## Unequal rates and extreme inputs

The [native tests](https://github.com/MateoBodon/quant-pricer-cpp/blob/main/tests/test_black_scholes.cpp)
cover three cases the grid could miss. Use the native test command
in the [README](../../README.md).

**A tie with unequal rates.** All 32 grid ties have `S = K` and `r = q`,
so their calendar theta is zero. Set the strike of the opening call to
the computed forward, without rounding it for display. Call theta at
the tie is `(q − r)A / 2`, about −1.940498. The put has the opposite
sign. The test checks both signs of the rate spread.

**The order of multiplication.** At spot 100, strike `1e308`,
rate 2, yield zero and three years left, the first correction passed
the grid but returned NaN for the unexercised call's theta and rho.
It multiplied the strike by the rate or time before discounting. The
revised code returns zero immediately for the call. For the put it
first forms `B = 1e308 × exp(−6)`, then computes theta `2B` and rho `−3B`.

**Overflow before cancellation.**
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
