# The hedge on a knock-in put

An up-and-in put priced at 1.18 on a coarse grid and on a fine one.
Both grids gave a negative delta. A direct calculation gives a positive
slope until the stock touches the barrier.

## Expected behavior

- Hold the barrier fixed when differentiating. A knock-in and a
  knock-out without rebates must add to the ordinary option in price,
  delta and gamma. Check each leg against a separate calculation too.
- Return the same price when a caller also asks for sensitivities.
  Handle a hit at the starting price before stepping back from expiry.
- Keep a first-hit cash payment independent of the strike. Test a
  rebate separately from a payoff that can survive only in the last
  cent before the barrier.
- Make the calculation available through Python and show how to
  investigate a discrepancy between price and hedge.

The [put example](../product/BARRIER_PUT.md) gives the reflected price
and derivatives. The [test record](../agent_runs/20261230_143700_ticket-110_barrier-greeks/TESTS.md)
includes a low-volatility case where the price alone is misleading.
