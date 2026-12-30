# Reproducing the loss forecast tests

## Run the reference calculation

Use Python 3.12 in the repository root. The first command checks
short histories without a native build. The second compares
rejection rates at a fixed number of trials.

```sh
python3 -IB tests/test_coverage_exact_fast.py
python3 scripts/coverage_exact.py --alpha 0.99 --trials 250
```

For the original euro dates, follow the
[download instructions](../../Coverage.md) and run

```sh
python3 scripts/coverage_exact.py --alpha 0.99 \
  --by-year --observations-csv \
  euro-daily.csv
```

The final Python block in the guide counts placements that put
at least 14 breaches in one year. It runs without the daily CSV.

## Compare with the reporting script

The [source study](https://github.com/MateoBodon/MateoBodon/tree/5b63f1cbd3ff3f01085e2fe29b451eed9f4ead51/guides/euro)
provides `check.py` and `losses.html`. Save both alongside
`euro-daily.csv` outside the repository. Save the ECB’s
[historical ZIP](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip)
in the same directory. Use the reporting environment with the
current extension, NumPy, pandas and matplotlib. Set `pricer` to
the absolute repository path. Start with unused output names.

```sh
python3 check.py --archive eurofxref-hist.zip \
  --returns returns.csv --compare euro-daily.csv

python3 "$pricer/scripts/report.py" \
  --returns-csv returns.csv --alpha 0.99 \
  --output-png losses.png --observations-csv daily.csv
python3 check.py --compare daily.csv
python3 "$pricer/scripts/coverage_exact.py" \
  --alpha 0.99 --observations-csv daily.csv --by-year
```

The historical file can include later dates. The checker compares
the fixed range with the source study. A revision to those inputs
requires investigation before comparing results.

## Native checks and guide

The local build used Apple clang 21, Python 3.12, the pinned
submodules and one worker. See the [build guide](../../RUNBOOK.md)
for setup. These commands show `build` as the separate build directory.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DFETCHCONTENT_FULLY_DISCONNECTED=ON \
  -DQUANT_ENABLE_OPENMP=OFF -DQUANT_ENABLE_PYBIND=ON \
  -Dpybind11_DIR="$(python -B -m pybind11 --cmakedir)" \
  -DPython3_EXECUTABLE="$(command -v python)" \
  -DCMAKE_INTERPROCEDURAL_OPTIMIZATION=OFF \
  -DCMAKE_CXX_FLAGS="-fno-modules" -DCMAKE_C_FLAGS="-fno-modules"
cmake --build build --target asian_samples unit_tests \
  quant_cli pyquant_pricer bench_mc --parallel 1
unset QUANT_MANIFEST_PATH
ctest --test-dir build -L FAST --output-on-failure -j 1
doxygen Doxyfile
```

The Pages workflow also copies `docs/images` to `docs/html/docs/images`.
Open the [chart source](../../images/euro-coverage.html) directly in
a browser for an offline check. Compare 2023 with 2024, return to
the full period and expand the table of probabilities.
