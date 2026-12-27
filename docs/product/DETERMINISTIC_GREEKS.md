# Why a call below strike has delta

A price test alone would have passed. With spot 98, strike 100, rate 5%,
yield 1% and one year to expiry, a zero-volatility call costs **1.901941**
in both v0.4.0 and the corrected source. The disagreement appears when
we ask how much that price will change.

| One call | v0.4.0 | Corrected source |
| --- | ---: | ---: |
| Price | 1.901941 | 1.901941 |
| Delta, per unit of spot | 0 | 0.990050 |
| Calendar theta, per year | +3.785898 | −3.785898 |

At zero volatility the forward is the only possible terminal spot in the
model. Here it is `98 × exp(0.05 − 0.01) = 101.999456`. After discounting,
the call is worth the positive part of the difference between **97.024884**
of prepaid spot and **95.122942** of discounted strike.

## Check the slope yourself

- **Spot rises to 99.** The forward stays above 100. Price rises to
  2.891991. The change equals delta because this stretch is linear.
- **Spot falls to 95.** The forward drops below strike. A delta estimate
  implies a loss of 2.970150. Full repricing gives a loss of only 1.901941.
  The call cannot fall below zero.
- **One day passes.** Hold spot fixed and shorten the remaining time.
  The price falls. The old implementation differentiated with respect to
  *remaining* time. Calendar theta needs the opposite sign.

Use the [interactive calculation in the README](../../README.md). Save
the raw HTML and open it locally. Select a call or put, change
the carry, or try an exact tie. The page recomputes the formulas in JavaScript.
The cash-flow test uses the compiled library.

## Where the formula changes

Let `S` denote spot, `K` strike, `r` the rate, `q` the dividend yield and
`T` remaining years. Both rates compound continuously. At positive time and
zero volatility the two discounted legs are `A = S exp(−qT)` and
`B = K exp(−rT)`. A call pays off if `A > B`, equivalently if
`F = S exp((r−q)T) > K`. A put reverses that test.

| Per unit, before expiry | Call with F > K | Put with F < K |
| --- | --- | --- |
| Price | A − B | B − A |
| Delta | exp(−qT) | −exp(−qT) |
| Calendar theta | qA − rB | rB − qA |
| Rho | TB | −TB |

Away from the boundary an unexercised option has zero sensitivities.
Gamma and vega are zero on both sides. At **exact floating-point equality**
of forward and strike, delta, theta and rho use the midpoint of the two
slopes. Vega takes its right derivative `A sqrt(T / (2π))`. There is no
finite gamma at the bend. The API returns zero as a convention. A rounding
difference can move an input to one side of an exact tie.

At **expiry** the implementation checks intrinsic value first. Delta is
+1 for an in-the-money call or −1 for an in-the-money put, half those
values at a tie, and zero otherwise. All other Greeks return zero.

## What caught the error

The original QuantLib test used positive volatilities. Both versions passed.
The new [cash-flow test](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/tests/test_zero_volatility_fast.py)
instead differences the discounted payoff directly in 70-digit decimal
arithmetic. It uses symmetric steps of `1e-18` for spot, calendar time and
rate, then checks the binary64 outputs at absolute or relative tolerance
`1e-10`. The vega limit and gamma convention are checked separately.

The grid crosses two option types, two quantities, five spots, six rate and
yield pairs, and four maturities. Each row counts once if any column fails.

| Rows with a mismatch | v0.4.0 | Corrected source |
| --- | ---: | ---: |
| Away from the boundary | 248 of 448 | 0 of 448 |
| At the boundary | 32 of 32 | 0 of 32 |

Every price passed in both builds. These are targeted inputs, so the fraction
of failing rows says nothing about how often the bug affects a real book.
The [recorded results](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/RESULTS.md)
break down failures by column. The [reproduction steps](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/docs/agent_runs/20261227_040042_ticket-100_deterministic-greeks/COMMANDS.md)
compare the original release with the revision on one Apple arm64 host.

### The first fix passed all 480 rows and still overflowed

Set the strike to `1e308`, the rate to 2 and maturity to three years.
With spot 100, no dividends and zero volatility, the call is worthless.
Computing `rK` or `TK` first overflows. Multiplying infinity by the call’s
zero exercise weight then yields NaN. The revision returns early for the
call. For the put, discounting first gives finite theta `2B` and rho `−3B`,
where `B = 1e308 × exp(−6)`. Extreme inputs can still overflow other terms.

A separate correction keeps small scalar put deltas at positive volatility
by evaluating the lower normal tail directly. The portfolio path already
did that. See the [native regressions](https://github.com/MateoBodon/quant-pricer-cpp/blob/fd52fa42d2c198630743f16e3406598610ee8f29/tests/test_black_scholes.cpp)
and [portfolio contract](DERIVATIVES_SYSTEM_HUB.md).

Codex implemented the correction, generated and reviewed the tests, and
prepared this explanation. The public v0.4.0 wheels predate the change.
