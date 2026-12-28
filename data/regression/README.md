# Synthetic regression inputs

These four CSVs are derived from the marked [Black–Scholes sample](https://github.com/MateoBodon/quant-pricer-cpp/commit/b8047bffa3ec30e53f9f65f0a897cbb685751a25). The WRDS filenames follow the pipeline schema. The dates label synthetic test cases. No market observations enter this fixture.

[The original receipt](https://github.com/MateoBodon/quant-pricer-cpp/blob/56545f2696b7005e472392bfac7975f4cb6c3d13/docs/artifacts/manifest.json) records the sample run. Its CSVs remain byte-for-byte unchanged. The generated charts remain in that revision. The hash checks in `scripts/frozen_regression.py` require the full set, including the comparison used for the hedge tolerance.

Run the two checks from the project root with the Python test dependencies installed.

```sh
python3 tests/test_metrics_snapshot_fast.py
python3 tests/test_wrds_realdata_export_fast.py
```

Only `--frozen-regression` selects these inputs in the summary generator and exporter. For a new run, supply its own generated files. Neither reader fills a missing file from this directory.
