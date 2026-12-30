# Regenerate the comparison

From a full checkout, use the Python dependencies in the
[runbook](../../RUNBOOK.md). The four regression tables are model
outputs. The commands write the new report outside the archive.

```sh
python3 -IB tests/test_metrics_snapshot_fast.py
python3 -IB tests/test_benchmark_protocol_fast.py
python3 -IB scripts/check_data_policy.py
dest=$(mktemp -d)
python3 -B scripts/generate_metrics_summary.py \
  --frozen-regression \
  --manifest docs/artifacts/manifest.json \
  --output-json "$dest/report.json" \
  --output-md "$dest/report.md"
pandoc --from=gfm --to=html "$dest/report.md" -o "$dest/report.html"
```

Open the rendered report. The European call table should show
0.00754518 on the Monte Carlo row and 0.00058701 on the finite
differences row. The grid section reports a single absolute error on
the finest grid. The projected sampling ratios are dimensionless.

The final conversion uses Pandoc to exercise GitHub-flavored Markdown.
It is optional when using the generator.
