# When the forward crosses the strike

The old zero-volatility price discounted the forward payoff correctly, while
delta tested spot against strike. Theta differentiated remaining maturity
instead of calendar time. C++ scalar put delta also lost representable small
values when subtracting one from a rounded normal CDF. The positive-volatility
portfolio path already used the lower tail directly.

| Diagnostic | v0.4.0 failures | Candidate failures |
| --- | ---: | ---: |
| Rows away from the kink | 248 / 448 | 0 / 448 |
| Rows at the exact kink | 32 / 32 | 0 / 32 |
| Delta | 264 / 480 | 0 / 480 |
| Calendar theta | 192 / 480 | 0 / 480 |
| Vega | 32 / 480 | 0 / 480 |
| Rho | 32 / 480 | 0 / 480 |
| Price, quantity-weighted value, gamma | 0 each | 0 each |

Column counts overlap. The grid intentionally targets boundary behavior.
Its failure frequency cannot estimate the frequency in real portfolios.
The 32 ties test a documented convention. At these ties a classical
two-sided delta or rho need not exist. Gamma is zero by convention.

The oracle prices the positive part of the discounted cash-flow spread with
70-digit Decimal arithmetic and uses symmetric increments of `1e-18` in spot,
rate and calendar time. It uses the ATM right derivative of the error-function
price for vega at exact ties. Final comparisons use binary64 and accept
absolute **or** relative error no larger than `1e-10`. The largest candidate
Greek error was `1.14e-13` in quantity-weighted rho.

The original QuantLib check passed both before and after the change. It
samples positive volatilities and did not expose the deterministic branch.
The new tests run in the native suite and the installed-wheel contract.
These local regression results do not update release benchmarks.

## A review finding beyond the 480 rows

At spot 100, strike `1e308`, rate 2, yield 0, volatility 0 and maturity 3,
the first patch computed `r*K` and `K*T` before discounting. Both products
overflow. Despite passing the original grid, that patch returned NaN for
the unexercised call's theta and rho, and infinities for the put. In v0.4.0
the call and put rho were finite, but put theta was already nonfinite.

The revision returns early for unexercised positions. For the put it forms
`B = K exp(-6)` first, then returns calendar theta `2B` and rho `-3B`.
The near-limit example runs separately in the C++ suite and wheel smoke
test, without changing the grid above. These checks cover specific finite
results. A forward or discount outside the binary64 range can still overflow.
