# Ticket 105 · Heston prices and simulation error

Two calls on the same stock expire in seven days. The call with the
higher strike used to cost more. A separate implementation used for
calibration could return a negative premium even at the money. Trace
both prices before asking the optimizer to fit another surface.

## Acceptance

- Test calls, puts and spreads against independent calculations on
  the original strike grid and a separate set of contracts. Record
  refusals. Keep the accuracy targets and the binding test precision.
- Check the variance distribution and stock update separately. Include
  a case where the second moment exists for an isolated step but
  fails over two steps.
- Compare the corrected method with both Euler treatments of negative
  proposals. Keep the historical inputs. Separate a signed difference
  from an estimate of typical error over repeated runs.
- Exercise the installed wheel, including failures in a later batch
  worker. Check which contracts enter a fit and what the charts show.
  Preserve dated reports and the release workflow.

[Results](../agent_runs/20261230_000420_ticket-105_heston-pricing/RESULTS.md) ·
[Checks](../agent_runs/20261230_000420_ticket-105_heston-pricing/TESTS.md) ·
[Derivations](../Heston.md)
