# Comparable Heston fits across dates

If two surfaces differ only in their valuation date, the order in
which they appear on the command line should have no effect on the
fit. The earlier series tools incremented the seed for every file.
They then sorted the summary by date and left the manifest entries
in file order.

The [comparison](../../data/README.md#fit-several-dates) needs the
same starting points for every surface, consistent defaults across
the three commands and a way to trace a fitted parameter back to
its input. Keep the distinction between a loss on price and a loss
on implied volatility. Preserve the parameter names in both CSVs.

A failed fit on the second date should leave the first date’s
earlier report intact. Check the destinations before writing, stage
all dates together and keep the previous files until replacement
succeeds. Include the manifest in that check even when the caller
asks to skip its update.

The [regression checks](../../tests/test_heston_series_fast.py)
use temporary copies of the repository’s mathematical surface.
They exercise the reporting commands without introducing a new
calibration dataset or changing the optimizer’s accuracy criteria.
