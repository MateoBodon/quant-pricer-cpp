# Ticket 104 · Sampling error and option payoffs

A one-year call priced above the value of its underlying stock. In a
second case a control variate gave the wrong price on every path and
reported essentially no uncertainty. Find the source of both failures
and establish which comparisons a reader can reproduce.

## Acceptance

- Check the Sobol directions against a second implementation. Separate
  one fixed net from independently shifted runs. Compare individual
  prices with a closed form on a common grid.
- Check Asian fixing dates, antithetic lookback paths, rate changes
  within a European time step and calendar theta near expiry.
- Verify empirical expected shortfall, breach probabilities and
  adjacent transition counts with hand calculations.
- Make the CLI, Python bindings, reader examples and benchmark units
  agree. Preserve the original benchmark and release evidence.

[Results](../agent_runs/20261229_121000_ticket-104_sampling-and-risk/RESULTS.md) ·
[Checks](../agent_runs/20261229_121000_ticket-104_sampling-and-risk/TESTS.md)
