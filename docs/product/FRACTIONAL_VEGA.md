# Would you notice a missing nine hours?

A synthetic call has **1 day and 9 hours** left. Imagine a service that
receives the right maturity for every calculation except vega. It rounds
that one maturity to the nearest whole day.

| Signed position, 3.5 calls | Vega per unit of volatility |
| --- | ---: |
| Correct time, 1.375 days | 4.330163 |
| Vega computed at 1 day | 3.219876 |
| Slope of position value at the correct time | 4.330163 |

The error is about **25.64%**. Prices and values still match because this
example changes only the returned vega. Calls and puts at the same strike
also retain equal vegas. A test of their difference alone would pass.

The native library passed the fractional-time check. The error above was
introduced deliberately. The example is the largest sensitivity impact
among the original calls, measured as the absolute vega error
times 0.01 divided by absolute spot notional. Its frequency in practice is unknown.

## Reproduce the check

Use the illustrated branch containing
[the test](../../tests/test_fractional_vega.py), with the Python extension
installed as in the [README](../../README.md). The earlier implementation
commit alone predates this test.

```bash
python tests/test_fractional_vega.py -v
```

Each of 48 groups contains a call and put and a second pair with adjusted
spot and dividend yield that keep the same forward. The 192 rows cover
both long and short positions. Time is in years with a 365-day denominator.
The displayed call is row 12, counting from zero. It was selected after
running the panel.

The first test compares vega with a separately evaluated analytic expression.
It also shifts annualized volatility up and down by 0.00001 and divides the
change in **signed position value** by twice the shift. A one percentage
point change in volatility is 0.01 in these units.

The second test changes only vega. At least one row fails the slope
comparison in every group. On integer-day inputs the rounding is invisible.
In the independent review the original 60 dated QuantLib positions all
missed this injected error. A continuous-time QuantLib reference caught
it on the fractional panel. Both the choice of inputs and the comparison
matter.

The slope test can miss a consistent error in price and vega. Keep the
external reference. These tolerances are for the stated synthetic panel,
away from expiry and zero volatility. See the
[zero-volatility guide](DETERMINISTIC_GREEKS.md) for the separate boundary
case.

OpenAI Codex constructed the example, wrote the tests and ran the checks.
The pricing code and released benchmarks are unchanged.
