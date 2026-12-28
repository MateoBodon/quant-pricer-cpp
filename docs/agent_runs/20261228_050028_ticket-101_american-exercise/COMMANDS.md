# Run the exercise checks

Start in a checkout with the submodules initialized. Use a fresh
Python 3.12 environment with NumPy, pybind11 and the project build
requirements available. The local check used Apple Clang 21 and
one build job. The example uses the installed extension first.

```sh
python -m pip install .
python -IB tests/test_python_american_fast.py -v
python -IB python/examples/check_american_exercise.py
```

For the native builds, first configure with OpenMP off. Repeat with
`build-omp` and `-DQUANT_ENABLE_OPENMP=ON` on a host with the runtime.

```sh
export OMP_NUM_THREADS=1
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DQUANT_ENABLE_OPENMP=OFF -DQUANT_ENABLE_PYBIND=ON \
  -DPython3_EXECUTABLE="$(command -v python)" \
  -Dpybind11_DIR="$(python -IB -m pybind11 --cmakedir)"
cmake --build build --target unit_tests quant_cli pyquant_pricer -j 1
ctest --test-dir build -R '^(American(Fast|Slow)\.|cli_smoke_fast$|python_american_fast$)' \
  --output-on-failure -j 1
PYTHONPATH="$PWD/build/python" python python/examples/check_american_exercise.py
```

The following checks give 25, 34 and about 5 × 10⁻⁹ respectively.
The first uses zero volatility. The next uses a two-step tree. The
last checks a small currency unit with an absolute solver tolerance.

```sh
./build/quant_cli american lsmc put 100 125 0.22314355131420976 0 0 1 32 1 17 1 --json
./build/quant_cli american binomial put 100 125 0.22314355131420976 0 0.6931471805599453 2 2 --json
./build/quant_cli american psor put 5e-9 1e-8 .05 0 .2 1 81 50 4 1 0 0 1.5 8000 1e-18 --json
```

## Reader and package checks

In a separate checkout with the development requirements, use a
Python 3.12 environment with `build` installed. Run the packaging
commands in a fresh directory tree without old archives or wheels.

```sh
python tests/test_data_policy_fast.py
python tests/test_python_sdist_release_fast.py
ctest --test-dir build -L FAST --output-on-failure -j 1
ctest --test-dir build -L SLOW --output-on-failure -j 1
python -m build --sdist --outdir ../packages
python python/scripts/validate_sdist.py ../packages/*.tar.gz
python -m pip wheel ../packages/*.tar.gz --no-deps --wheel-dir ../packages
python -m pip install ../packages/*.whl
python -IB python/scripts/cibw_test_suite.py
python -IB tests/test_python_american_fast.py -v
python -IB python/examples/check_american_exercise.py
ctest --test-dir build -R 'metrics_snapshot_fast|protocol_config_guard_fast' --output-on-failure -j 1
ctest --test-dir build -R '^(metrics_snapshot_fast|wrds_realdata_export_fast|data_policy_guard_fast|wrds_asof_poison_fast)$' --output-on-failure -j 1
ctest --test-dir build -R '^wrds_realdata_export_fast$' --output-on-failure -j 1
doxygen Doxyfile
```

The Pages workflow copies images separately after Doxygen finishes.
The [regression instructions](../../../data/regression/README.md) use
the frozen CSVs without running the market-data pipeline.
