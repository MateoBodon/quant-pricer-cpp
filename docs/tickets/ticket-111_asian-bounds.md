# Pricing error for an arithmetic average

Both samplers can agree while pricing the wrong contract. The
Python report gave their dispersion at 12 fixings but had no
independent price for computing error. The C++ benchmark uses
64 fixings and needs a separate check.

## Acceptance criteria

- Bound the price under the stated model without using either
  sampler. Check one and two dates directly. Account for the
  unbounded upper tail and show the effect of refining the grid.
- Reproduce each native mean from the 16 individual runs. Keep
  any follow-up sample separate. Preserve the path counts, dates,
  controls and original seeds.
- Calculate the range of root mean square error for each set of
  measured prices. Keep the historical projection columns intact.
  Exclude the reference calculation from timing.
- Make the [calculation](../Asian.md) and the
  [evidence](../agent_runs/20261230_175300_ticket-111_asian-bounds/RESULTS.md)
  available from the pricing guides.
