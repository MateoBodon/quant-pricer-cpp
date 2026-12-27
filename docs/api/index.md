# quant-pricer-cpp

The C++20 library prices options, computes sensitivities and reprices a
book under user-supplied shocks. Start with `quant::portfolio::price_risk`
for the local sensitivities of European calls and puts. Use
`quant::portfolio::scenario_pnl` to measure the effect of a specific change
in market inputs or time.

## When the forward crosses the strike

At zero volatility a one-year call with spot 98, strike 100, rate 5% and
dividend yield 1% will pay out under the model. Its forward is almost 102.
The v0.4.0 price was correct, yet the release returned zero delta. The
[source correction](../product/DETERMINISTIC_GREEKS.md) explains the
exercise rule and how to handle an exact tie.

@image html forward-boundary.svg "The one-year call starts to gain value at spot 96.08. Its slope at 98 is 0.99005."

## Explore the library

- [Portfolio contract](../product/DERIVATIVES_SYSTEM_HUB.md) covers units,
  array shapes, scenario attribution, release timings and comparison with QuantLib.
- `quant::bs` gives analytic Black–Scholes prices, Greeks and implied volatility.
- `quant::mc` includes counter-based random numbers, Sobol sequences and
  Brownian bridges. `quant::pde` provides finite-difference solvers.
- `quant::heston` includes analytic pricing and an experimental simulation
  with known bias. Separate namespaces cover barriers, Asians and early exercise.

Run `doxygen Doxyfile` at the repository root to build the C++ reference
under `docs/html/`. The published Pages workflow also copies images and
validation artifacts.
