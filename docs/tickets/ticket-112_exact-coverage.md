# Calibrating a loss forecast with few breaches

With 250 independent 99% forecasts, the probability of no breaches
is already greater than 5%. A test that always flags that outcome
rejects too often, even before counting the other tail.

## Scope

- Keep the C++ statistics, confidence convention, historical reports
  and stored results unchanged. Offer a finite reference calculation
  for the same statistics, including exact ties.
- Read the scored daily export with an explicit confidence. Check
  order, dates, losses, thresholds and flags. Retain cross-year pairs
  in the full history.
- Compare every small binary history with a direct likelihood
  calculation. Verify the euro results against independent counts and
  a current build of the extension.
- Show how a change in the reference distribution affects a test
  decision and what the breach dates say about dependence.

The [guide](../Coverage.md) gives the results and commands. The
[test record](../agent_runs/20261230_205100_ticket-112_exact-coverage/TESTS.md)
describes the independent calculations and the errors found in review.
