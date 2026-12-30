# Option sensitivities and their units

<a name="greeks-implementation-notes"></a>

A Greek measures the change in today's value as one input moves.
The sign, size of the input change and time convention matter. For
example, a vega of 18 means that an increase in annual volatility
from 20% to 21% adds about 0.18 to the model value.

## Black–Scholes

The [scalar functions](../include/quant/black_scholes.hpp) return
sensitivities per option. In the [portfolio API](product/DERIVATIVES_SYSTEM_HUB.md)
all Greeks include the signed quantity. Use the unit price column when
comparing a single contract with a scalar result.

- Delta is the slope with respect to spot. Gamma is the change in
  that slope per unit of spot.
- Vega and rho use a full unit of annual volatility or continuously
  compounded rate. Multiply by 0.01 for one percentage point.
- Calendar theta is the change per elapsed year at fixed spot. For
  one day on a 365-day clock, divide by 365. Near expiry, reprice
  after changing the time because the slope can change rapidly.

At zero volatility the price has a bend where the forward equals the
strike. At that point the API returns a midpoint delta and zero gamma.
The latter is a convention because there is no finite second derivative.
See the [one-sided limits](product/DETERMINISTIC_GREEKS.md) and the
[effect of fractional days on vega](product/FRACTIONAL_VEGA.md).

<a name="reporting"></a>

<a name="monte-carlo-greeks"></a>

## Monte Carlo

For a European call with positive time `T`, constant positive volatility
`σ`, spot `S` and rate `r`, write `Z` for the standard normal draw,
`X` for the resulting terminal stock and `P` for the discounted payoff.
The [implementation](../src/mc.cpp) uses different estimators because
the payoff has a kink at the strike.

**Delta.** Differentiate the terminal stock on each path where the
option finishes in the money. The discounted derivative `D` is
`exp(−rT) X / S` on those paths and zero elsewhere.

**Vega.** The likelihood-ratio method changes the weight assigned to
each payoff. A path contributes

```text
P × ((Z² − 1) / σ − Z √T)
```

**Gamma.** Differentiating the zero-or-one exercise indicator as if it
were smooth would miss the effect of paths crossing the strike. The
engine reports both a likelihood-ratio estimate and a mixed estimate.
Write `w = σ √T` for volatility over the remaining term. The
likelihood-ratio contribution is

```text
P × (Z² − 1 − w Z) / (S w)²
```

The mixed estimate differentiates the pathwise delta instead.

```text
D × (Z / w − 1) / S
```

Python exposes `gamma_lrm` and `gamma_mixed`. The CLI retains the JSON
key `gamma_pathwise` for the mixed estimate. The
[gamma comparison](../scripts/greeks_variance.py) gives both
estimators the same antithetic pairs. Its vertical axis measures
the standard error of the price sensitivity.

**Theta.** Calendar time advances as the remaining maturity shrinks.
Hold the draw fixed and differentiate the discounted payoff with respect
to time remaining, then reverse the sign. An out-of-the-money path
contributes zero. For a call that finishes in the money, the contribution
with dividend yield `q` and strike `K` is

```text
a = q + σ² / 2 − σ Z / (2 √T)
exp(−rT) × (X a − r K)
```

The distinction matters close to expiry. An at-the-money call with
spot and strike 100, zero rates and dividends, 20% annual volatility
and 0.0001 years left has [analytic theta](../src/black_scholes.cpp)
of about −399 per year. That is an instantaneous rate. The option is
worth only about 0.08, so multiplying theta by a whole day would give
a loss larger than the premium.

Antithetic sampling averages the two estimates in a pair before
accumulating statistics. With term structures, the Greek engine uses
effective rates and volatility derived from integrals over the term.
The reported theta holds those effective coefficients fixed. To
measure a calendar roll of a dated curve or a bump to one node,
reprice with the changed schedule.

The CLI computes Greeks with pseudorandom draws even when the price
comes from a Sobol run. Check `greeks_sampler` and `greeks_rng`
separately from the price settings.

<a name="american-greeks"></a>

<a name="pde-greeks"></a>

## Finite differences

The [European grid solver](../src/pde.cpp) fits a quadratic through
three neighboring values on the final spot grid. It evaluates the
price and its first two derivatives at the requested spot. When
requested, theta uses a difference between the last two time slices.
Check the stability of each sensitivity as the grid changes.

For an American option, `greeks_psor_bump` reprices around the starting
spot. Vary both the grid and the relative bump. A small price error can
dominate a second difference when the bump is very small.
