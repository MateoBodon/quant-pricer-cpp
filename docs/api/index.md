# quant-pricer-cpp

The C++20 library prices options and measures how their value changes.
For a book of European calls and puts, start with the
[portfolio contract](../product/DERIVATIVES_SYSTEM_HUB.md) for position columns,
units, shocks and benchmark workloads.

- **Price a book.** Use `quant::portfolio::price_risk` in C++ or
  `bs_portfolio_risk` in Python for prices and local sensitivities.
- **Reprice a shock.** Use `quant::portfolio::scenario_pnl` in C++ or
  `bs_portfolio_scenarios` in Python for the change in value.

## When a price check passes

At zero volatility a one-year call with spot 98, strike 100, rate 5% and
dividend yield 1% has a forward just under 102. The v0.4.0 release
priced the call correctly but returned zero delta. Raising spot to 99
adds about 0.99005 to the price.

@image html forward-boundary.svg "The call starts to gain value at spot 96.08. Its slope at 98 is 0.99005."

[Move spot across the boundary](https://mateobodon.com/work/quant-pricer)
to compare a linear estimate with the change in price.
The [zero-volatility guide](../product/DETERMINISTIC_GREEKS.md) explains
the correction, the exact forward tie and two ways calendar theta can
overflow. The [fractional-day test](../product/FRACTIONAL_VEGA.md)
shows how a deliberately rounded maturity changes vega while leaving
prices intact. The [README](../../README.md) identifies the source
revision and build commands.

## Explore the library

- `quant::bs` gives analytic Black–Scholes prices, Greeks and implied volatility.
- `quant::mc` includes counter-based random numbers, Sobol sequences and
  Brownian bridges. `quant::pde` provides finite-difference solvers.
- `quant::heston` includes analytic pricing and an experimental simulation
  with a known variance update error. Use the analytic method for reference.
  Separate namespaces cover barriers, Asians and early exercise.

Run `doxygen Doxyfile` at the repository root to build the C++ reference
under `docs/html/`.
