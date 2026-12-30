# Reproducing the comparison

Use the [development setup](../../RUNBOOK.md) with the submodules,
report dependencies and pybind11. These commands use `build` for
the out-of-tree build directory. The local run used Apple clang 21,
Python 3.12 and one worker.

## Build and test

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
```

To repeat the [two targeted checks](TESTS.md) after the first run,
use

```sh
ctest --test-dir build --rerun-failed --output-on-failure -j 1
ctest --test-dir build -R '^qmc_vs_prng_equal_time_fast$' \
  --output-on-failure -j 1
```

## Compare the individual estimates

```sh
build/bench_mc --benchmark_filter='^MC/Asian/' \
  --benchmark_min_time=0.001s --benchmark_repetitions=1 \
  --benchmark_format=json
build/asian_samples --repeat > build/native.csv
python -B scripts/asian_bounds.py --native < build/native.csv
python -B scripts/asian_bounds.py
```

Compare the means and standard errors for seeds 1 through 16
with the benchmark counters. The [figure](../../Asian.md) uses
the shifted Sobol column, split after row 16. The dots mark the
means. Each bar extends two estimated standard errors in either
direction. Both rows use the same price axis and the bounds
printed by `--native`.

To reproduce the [convergence table](RESULTS.md), vary the
resolution while holding the dates fixed.

```sh
for n in 12 64
do
  for r in 128 256 512 1024 2048
  do
    python scripts/asian_bounds.py --fixings "$n" --resolution "$r"
  done
done
```

For the separate Python experiment, use the
[chart command](../../Results.md#measuring-pricing-error). It puts
the chart, both CSV files and the manifest in a fresh directory.

## Check the installed examples

In a new environment using the [sparse checkout](../../../README.md#run-the-corrected-source),
run

```sh
python -m pip install --no-compile .
python -IB python/examples/portfolio_risk.py
python -IB tests/test_zero_volatility_fast.py
python -IB python/examples/barrier_put.py
python -IB python/examples/check_american_exercise.py
```
