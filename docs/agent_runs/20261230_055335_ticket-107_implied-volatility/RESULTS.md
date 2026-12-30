# Where precision matters

At spot 100 and strike 90, the seven-day call with no interest
or dividends printed 10. The old command then reported 0.0001%
annual volatility. The new price is 10.000043966691756 on the
tested build. Its inverse recovers 20% to eleven decimal places
in annual decimal units.

With five days left and a 5% interest rate, the old output of
10.0616 fell below the lower bound. The next command printed
`{"iv":nan}` and exited successfully. The revised command preserves
10.061624057825671 on this build. Its inverse also recovers 20%.
Feeding it the old rounded value produces an error.

A cent quote of 10.00 does not identify 20%. At seven days, the
[interval](../../product/IMPLIED_VOLATILITY.md) starts at zero
and ends just below 28.90%. Even a full double loses the time value
of the one-day call. The put still carries about 3.84 × 10⁻²⁵.

## Numerical scope

Subtracting separately discounted legs near the forward strike
can erase the spread before either inversion or pricing. The
revised calculation preserves the difference at equal rates and
uses the log ratio and `expm1` for small spreads at unequal rates.
Independent rounding of a quote and its lower bound can still
place them a representable step apart. The solver rejects a quote
below its computed bound.

The [polynomial error bound](../../product/NORMAL_TAIL.md)
applies to the approximation with exact coefficients. The
evaluation and the conditioning of the implied volatility need
separate checks. The earlier batch timings and frozen validation
reports describe their original builds.

## Position and scenario values

The first revision used the new formula for single options while
the risk calculation still subtracted two discounted legs. A put
priced near 11.72 exposed a difference of about 9 × 10⁻¹⁵. That
difference could change the displayed cent on a price deliberately
placed at a rounding boundary. The risk calculation now calls the
same price function as the scenario engine.

There was a second source of disagreement. A volatility shock
cannot affect a call that has expired, but a fractional short of
23.7 calls with a payoff of 10 showed a gain of about 7 × 10⁻¹⁵
on Apple silicon. The starting value had been rounded while the
processor could combine the second multiplication and subtraction.
Subtracting the premiums before multiplying by the holding gives
zero on this case.
