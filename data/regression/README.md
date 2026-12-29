# Frozen regression inputs

<a name="synthetic-regression-inputs"></a>

These four CSVs preserve the outputs of a [Black–Scholes sample](https://github.com/MateoBodon/quant-pricer-cpp/commit/b8047bffa3ec30e53f9f65f0a897cbb685751a25).
Their WRDS filenames describe the pipeline schema. The dates label
model-generated test cases. No market observations enter this fixture.

The [original manifest](https://github.com/MateoBodon/quant-pricer-cpp/blob/56545f2696b7005e472392bfac7975f4cb6c3d13/docs/artifacts/manifest.json)
records the earlier paths. The CSVs have the same contents. The
[hash checks](../../scripts/frozen_regression.py) require all four,
including the comparison used for the hedge tolerance.

From a full checkout with the [test dependencies](../../docs/RUNBOOK.md)
installed, run

```sh
python3 tests/test_metrics_snapshot_fast.py
python3 tests/test_wrds_realdata_export_fast.py
```

Only `--frozen-regression` selects these files in the summary generator
and exporter. For a new run, supply the files the run produced.
Neither tool fills a missing file from this directory.
