# WRDS sample and regression checks

<a name="what-the-wrds-sample-checks"></a>

The archived WRDS tables test the calibration and reporting code with
Black–Scholes examples. Their dates identify test cases. The reported
errors measure how the pipeline handles those inputs and cannot
establish a fit to exchange quotes.

The [frozen regression tables](../data/regression/README.md) let you
compare the current report with the original without a data account.
The old manifest lists the locations used at the time of the run.
New runs read their own outputs. A missing file causes a failure
instead of a substitution from the archive.
