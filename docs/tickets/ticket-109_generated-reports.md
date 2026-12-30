# Reports that match the inputs

A scaling plot for two thread counts was still present after a
one-thread benchmark ran in the same folder. The corresponding
table contained only the newer measurement. A separate risk
command could replace a returns file with its own summary.

## Expected behavior

- Keep the inputs intact. Reject an ambiguous column, duplicate
  path count or conflicting output before installing any report.
- Show the date of each loss when supplied. Save its prediction,
  loss and breach flag together so a reader can reconstruct the
  [forecast window](../Design.md#daily-loss-forecasts).
- Require a [new destination](../RUNBOOK.md#timing-the-native-solvers)
  for a new benchmark. Produce a scaling plot only when the file
  reports more than one thread count.
- Distinguish the [error against a known price](../Results.md#measuring-pricing-error)
  from the variation across estimates. Keep the historical
  projection columns readable.

The [checks](../agent_runs/20261230_081944_ticket-109_generated-reports/TESTS.md)
cover the original failures, a failed save, and the correspondence
between the input, table and chart. The measurements and evaluation
grids in the archive stay fixed.
