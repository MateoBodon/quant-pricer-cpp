# Reproducing the report checks

Use a [development build](../../RUNBOOK.md#setup) with Python 3.12,
the reporting packages and the current Python extension.
Run the tests from the repository root.

```sh
python -B tests/test_data_policy_fast.py
python -B tests/test_var_report_fast.py
python -B tests/test_benchmark_protocol_fast.py
python -B tests/test_qmc_fast.py
python -B tests/test_greeks_reliability_fast.py
python -B tests/test_heston_series_fast.py
python -B tests/test_artifacts_root_guard_fast.py
```

## Preparing the returns file

Download the ECB’s [historical rates](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip)
into a new working directory. Run this conversion there and compare
the printed digest with the [selected series](SOURCES.md#checking-the-selected-observations).

```python
from csv import DictReader
from decimal import Decimal, getcontext
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

getcontext().prec = 42
with ZipFile("eurofxref-hist.zip") as archive:
    with archive.open("eurofxref-hist.csv") as raw:
        rates = sorted(
            (row["Date"], Decimal(row["USD"]))
            for row in DictReader(TextIOWrapper(raw, encoding="utf-8-sig"))
            if "2021-01-13" <= row["Date"] <= "2025-12-31"
        )

assert len(rates) == len({date for date, rate in rates}) == 1274
lines = "".join(f"{date},{rate}\n" for date, rate in rates)
print(sha256(lines.encode()).hexdigest())
with Path("returns.csv").open("x", encoding="ascii", newline="") as out:
    out.write("date,ret\n")
    for (_, first), (date, second) in zip(rates, rates[1:]):
        change = float(second / first - 1)
        out.write(f"{date},{change:.17g}\n")
```

## Comparing the chart and table

Back in the repository, set `work` to the absolute path to that
directory. The two commands should give the same breach count.

```sh
python scripts/report.py --returns-csv "$work/returns.csv" \
    --alpha 0.99 --output-png "$work/loss.png" \
    --observations-csv "$work/daily.csv"
python scripts/risk_backtest.py --csv "$work/returns.csv" \
    --alpha 0.99 --out "$work/summary.json"
```

## Sampling and sensitivity

Use the same directory to keep a separate manifest. Read
`projection_measurements.csv` for the European call errors.
The columns in `projection.csv` describe the historical projection.

```sh
(
    set -eu
    export QUANT_MANIFEST_PATH="$work/manifest.json"
    python scripts/qmc_vs_prng_equal_time.py --fast --seed 101 \
        --csv "$work/projection.csv" --output "$work/sampling.png"
    python scripts/greeks_reliability.py --fast --seed 1337 \
        --output-csv "$work/greeks.csv" --output-png "$work/greeks.png"
)
```

For the native comparison, start with a
[new measurement directory](../../RUNBOOK.md#timing-the-native-solvers)
in each build. Running the figure command again in the same folder
should stop before replacing any file.
