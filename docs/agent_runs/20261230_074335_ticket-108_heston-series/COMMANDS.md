# Repeating the Heston comparison

Start at the repository root with Python 3.12 and the
[developer packages](../../RUNBOOK.md#setup). These checks use
the Python pricing routine. They do not need a C++ build.

```sh
python -B tests/test_data_policy_fast.py
python -B tests/test_heston_series_fast.py
python -B tests/test_heston_fast.py
python -B tests/test_heston_safety_fast.py
python -B tests/test_heston_numerics_fast.py
python -B tests/test_artifacts_root_guard_fast.py
```

## One surface in three reports

Use a new temporary directory. Make a dated copy of the mathematical
surface so that only its position in the series changes. The results
remain in the temporary directory for inspection.

```sh
set -eu
work=$(mktemp -d)
export QUANT_MANIFEST_PATH="$work/log.json"
first="$work/20240614.csv"
earlier="$work/20240611.csv"
cp data/samples/spx_20240614_sample.csv "$first"
sed 's/2024-06-14/2024-06-11/g' "$first" > "$earlier"

python -B scripts/calibrate_heston.py \
    --input "$first" --output-dir "$work/single" --fast
python -B scripts/calibrate_heston_series.py \
    --inputs "$first" "$earlier" --artifacts-dir "$work/table" \
    --output "$work/table.csv" --fast
python -B scripts/heston_series_plot.py \
    --inputs "$first" --output-csv "$work/chart.csv" \
    --output-png "$work/chart.png" --fast

for dir in table series_runs
do
    cmp "$work/single/fit_20240614.csv" "$work/$dir/fit_20240614.csv"
    cmp "$work/single/fit_20240614.png" "$work/$dir/fit_20240614.png"
done
printf 'Inspect the estimates in %s\n' "$work"
```

Compare the `params` and `settings` fields of the three
`params_20240614.json` files. On a single installation the daily
tables and figures should also agree. Fonts and image encoders can
differ across machines.

## Input order

Keep the first shell open. This comparison uses a second date after
June 14 and the explicit settings from the plot regression.

```sh
later="$work/20240617.csv"
sed 's/2024-06-14/2024-06-17/g' "$first" > "$later"
compare_dates() {
    dest=$1
    shift
    QUANT_MANIFEST_PATH="$work/$dest.json" \
    python -B scripts/heston_series_plot.py \
        --inputs "$@" --fast --metric price --seed 23 --retries 2 \
        --output-csv "$work/$dest/aggregate.csv" \
        --output-png "$work/$dest/figure.png"
}
compare_dates order "$first" "$later"
compare_dates reverse "$later" "$first"
cmp "$work/order/figure.png" "$work/reverse/figure.png"
```

Read the fitted values by date. Comparing the full summary CSVs
as bytes would also compare the different output paths. Both
manifests should list the June 14 source and its digest first. The
command field preserves the argument order that the caller used.
