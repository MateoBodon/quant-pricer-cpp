# Local checks

## Barrier payoffs

Both control regressions failed on revision `998539ea`. All nine targeted
barrier tests passed with the repair. The two contracts below start at
100, carry no rebate and cannot pay. Both used a one-year horizon,
rate 3%, dividend yield 1%, volatility 20%, four steps, 2,048 antithetic
pairs, seed 17 and the counter generator.

| Contract with `--cv` | Earlier price | Corrected price |
| --- | ---: | ---: |
| Up-and-out call, strike 115, barrier 110 | 5.75156 | 0 |
| Down-and-out put, strike 85, barrier 90 | −6.27949 | 0 |

The CLI warned about `--cv` and reported zero standard error in each
case. For the call with a lower barrier at 95,
[the Python replay](../../Validation.md#knock-out-calls-and-the-stock-control)
matched the unadjusted call on the same paths. Integrating the
unrestricted lognormal law and subtracting the reflected density gave
4.09879748 for the call and 0.01097292 for the put. Both agreed with
the analytic implementation to within 1e−12 price units.

For a separate comparison, set spot 100, strike 102, rate 3%, yield 1%,
volatility 23%, expiry one year, four steps, 1,024 paths and seed 19.
Cross up and down barriers at 110 and 90, knock-ins and knock-outs,
calls and puts, and rebates of 0 and 0.75. Use each of three settings.

- The default sampler and generator.
- `Mt19937` without antithetics.
- Scrambled Sobol with Brownian bridge ordering.

With the control off, the price, standard error and interval endpoints
matched the earlier values in all 48 cases. On the earlier build the
default changed the result for every knock-out. After the repair,
default, enabled and disabled agreed throughout this comparison.

## Scheduled inputs

Two additional regressions failed before the schedule repair and
passed afterward. A separate five-step check covered an initial
knock-in, scheduled dividends and variances, rebates paid at each
step, an immediate hit and no hit. The values matched direct
discounting and a separate normal CDF calculation within 1e−12.

## Guides and interfaces

- The [README](../../../README.md) filter passed 45 native tests and
  the PDE and barrier filter passed 16. The selections overlap.
  The CLI printed call prices 1.90194 and 2.89199 and a two-step
  American put value of 34.
- The three Python examples and the four Python blocks in the guides
  ran against the repaired native library. A separate normal CDF
  calculation recovered the three position changes and total loss of
  1,186.35059438. The zero-volatility check matched all 480 rows.
  Fractional vega, American exercise, Heston batch documentation and
  release consistency checks passed.
- The C++ consumer linked against the local install and printed 8.82732.
  Clang tokens matched across the 22 headers edited only for comments.
  The binding changes outside the barrier solver were help strings.
- The optional calibration diagnostic caught a negative call price.
  This is a known error in the standalone script. It remains unresolved.
- Recalculating the archived medians and ranges reproduced the portfolio
  table. The two bar lengths use a common time scale. No performance
  benchmark or official artifact pipeline ran for this change.

## Browser checks

Doxygen 1.15.0 generated the reference. Local Chrome checks covered
the guides, compiled reference, Markdown previews, search, menu,
class list, keyboard navigation and responsive layouts.

The chart's prices, Greeks and position changes matched a separate
cash-flow calculation for 480 positions and 21 moves per position.
The largest absolute difference across those checks was below 1e−10.
The visual checks included calls, puts, short positions, the boundary,
both slider endpoints, zero moves, keyboard and touch input, reload,
back navigation, malformed links and the JavaScript-disabled fallback.
The local Pages preview revealed that an unqualified fragment could
point a shared link to the site root. The chart now preserves its path
when updating the URL.
