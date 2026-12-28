# Why the first exercise decision matters

A one-year put has spot 100 and strike 125. Suppose the stock and a
dollar both grow by 25% over the year with no uncertainty or dividends.
Exercise now pays 25. At expiry the stock is at the strike. The old
simulation returned zero because it omitted the first decision. The
current routine takes 25.

## Fit and valuation

With several dates, a path set to stop tomorrow can still be a good
candidate for exercise today. The old backward pass dropped that path.
The new pass discounts its future payoff and keeps it in the eligible
sample. An earlier exercise can replace a later one. A skipped
regression means wait. The diagnostic records why the fit was skipped.

Today's exercise decision compares the payoff with the mean continuation
value on the training paths. A second random stream then values that
fixed rule. Reusing those draws to decide when to start, or taking the
larger of the final estimate and intrinsic value, would select on noise.

The estimate concerns this policy on this exercise grid. The conditional
standard error uses the sample variance across independent valuation
units. Two antithetic paths count as one unit. Neither training uncertainty
nor approximation error is included. Changing the number of dates or
the regression basis can change the rule. Different C++ standard libraries
can transform the same random numbers into different normal draws.

## The requested spot belongs inside the grid

A fixed lower bound on a logarithmic grid priced a put at a different
spot when the units became small. The requested spot was 5 × 10⁻⁹ and
the strike was 10⁻⁸. The old result, about 5.57 × 10⁻¹⁰, was below
immediate exercise. The revised grid gives 5 × 10⁻⁹. Multiplying the
spot, strike and absolute tolerance by 10¹⁰ gives 50.

The solver advances from expiry toward the present using increasing
time to maturity. A value boundary retains the best fixed exercise
horizon seen so far. The upper slope condition uses the current neighboring
value and the actual spot interval. Neither boundary is exact on every
finite domain.

For each step, stop only when the largest absolute component of
`min(V − payoff, A V − rhs)` falls below tolerance. A small residual
measures the discrete solve. It cannot certify the continuous price.
The [example](../../../python/examples/check_american_exercise.py)
compares several grids with a European call that should never be
exercised early.

Codex implemented and tested the changes. All examples are mathematical
checks. The original release, pricing benchmarks and historical
uncertainty estimates have not been recomputed.

## Reading the original intervals

In the archived vega row the estimate is 38.3904. The two endpoints
are 37.2521 and 39.5287. The old generator used twice the nominal
half-width for each arm. The new generator draws each endpoint directly.
A separate axis for each unit keeps a narrow gamma interval visible.
These are nominal intervals from rounded output. The change corrects
the display, without assessing repeated-sample coverage.

The [historical numerical comparison](../../Results.md) explains why
some timing and projected-error tables cannot support performance
claims. The former plots remain in the earlier source revision.
The four [regression inputs](../../../data/regression/README.md) are
byte-identical to the earlier sample tables. Neither the numerical
campaign nor a market-data pipeline was refreshed.
