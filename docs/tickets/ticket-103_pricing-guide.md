# Ticket 103 · Barrier payoffs and the pricing guide

A zero-rebate knock-out call cannot pay if the upper barrier lies
below the strike and the stock starts below both. The earlier
simulation returned a positive price when the terminal stock control
was enabled. The C++ and Python parameter objects enabled it by default.

## Acceptance

- Show why conditioning the adjustment on survival changes the payoff.
- Price an impossible call and put at zero. Preserve the unadjusted
  estimates, uncertainty and vanilla Monte Carlo behavior.
- Check a knock-in active at inception with scheduled inputs. Use
  the rates through the crossing step when valuing a rebate.
- Keep the barrier API compatible and warn about `--cv` in the CLI.
- Give readers a reproducible check and a workaround for older builds.
- Trace a portfolio loss to individual options and distinguish
  aggregate timing from the cost of returning position detail.
- Exercise the public examples, reference pages and interactive chart,
  including narrow screens and shared links. Keep the benchmark data
  and earlier release files intact.

[Results](../agent_runs/20261229_101154_ticket-103_pricing-guide/RESULTS.md) ·
[Checks](../agent_runs/20261229_101154_ticket-103_pricing-guide/TESTS.md)
