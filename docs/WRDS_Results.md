# What the WRDS sample checks

The dates in the archived tables label Black–Scholes test cases.
They are not observed option quotes. The pipeline uses the WRDS column
names to test calibration and reporting. Those results cannot establish
market fit, trading profits or out-of-sample accuracy.

The [four frozen CSVs](../data/regression/README.md) reproduce the
regression checks without a market-data account. The original run
manifest and summary describe their former paths. New runs read their
own generated files. They never fall back to the frozen rows.
