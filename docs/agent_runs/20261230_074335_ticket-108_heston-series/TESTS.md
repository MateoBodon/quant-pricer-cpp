# Checks on printed estimates and saved files

The [six Python test programs](COMMANDS.md) passed with Python 3.12
on macOS. The [series tests](../../../tests/test_heston_series_fast.py)
exercise chronological order, the shared defaults and the paths
stored in each result. The [numerical tests](../../../tests/test_heston_numerics_fast.py)
cover repricing, tail cases and comparison with fixed QuantLib
values. The solver and its acceptance criteria are unchanged.

## Independent command checks

- Reversed the dates in the plotting command. Compared the five
  estimates and both root mean squared errors by date. Checked
  source order and record order separately.
- Ran the three commands with `--fast` and the default fit settings.
  For the common date, the estimates, errors and diagnostics
  matched. Both the fitted CSV and the daily figure were identical
  byte for byte on this installation.
- Saved a two-date report. Changed a volatility on the first date
  and made one on the second date negative. After the failed rerun,
  compared the digests of every daily file, the comparison CSV,
  the comparison figure and the manifest with the saved report.
- Tried to write over a disposable input. Checked direct paths,
  hard links, symbolic links and reserved manifest names separately.
  Forced an error at each replacement in a short report containing
  an existing file, a new file, a chart and a manifest. Each earlier
  file was restored and the new file was absent.

## Reading the figure

Inspected one, two and three dates as tables and longer series as
plots. The checks included nearly equal estimates, parameter limits,
unevenly spaced dates, flat series and zero volatility error.
The layout checks use constructed inputs. The command comparison
uses the [repository example](../../../data/README.md). No benchmark
or published calibration result changed.
