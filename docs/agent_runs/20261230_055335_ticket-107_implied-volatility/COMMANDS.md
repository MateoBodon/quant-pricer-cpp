# Reproduce the price and its inverse

Use the [development setup](../../../CONTRIBUTING.md#build-and-test)
with Python 3.12, pybind11 and the pinned submodules. Select a fresh
build directory and run the checks from the repository root.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
    -DQUANT_ENABLE_OPENMP=OFF -DQUANT_ENABLE_PYBIND=ON \
    -Dpybind11_DIR="$(python -IB -m pybind11 --cmakedir)" \
    -DPython3_EXECUTABLE="$(command -v python)"
cmake --build build --target quant_cli pyquant_pricer unit_tests -j 1
ctest --test-dir build -L FAST --output-on-failure
python -IB tests/test_mills.py
doxygen Doxyfile
```

To isolate the pricing and portfolio checks after the first hosted
failure, run this subset against the rebuilt extension.

```sh
ctest --test-dir build -L FAST --output-on-failure \
    -R 'PortfolioRisk|[Pp]ortfolio|[Bb]lack[Ss]choles|[Mm]ills|python_heston_analytic_binding|cli_fast'
```

Pass the printed price directly to the next command.

```sh
t=0.019178082191780823
p=$(build/quant_cli bs 100 90 0 0 .2 "$t" call)
printf '%s\n' "$p"
build/quant_cli iv call 100 90 0 0 "$t" "$p" --json
t=0.0136986301369863
p=$(build/quant_cli bs 100 90 .05 0 .2 "$t" call)
printf '%s\n' "$p"
build/quant_cli iv call 100 90 .05 0 "$t" "$p" --json
```

For the Python checks, install the wheel in a separate environment.
Keep the development interpreter available for building it.

```sh
dest=$(mktemp -d)
python -m venv "$dest/reader"
SKBUILD_BUILD_DIR="$dest/build" CMAKE_BUILD_PARALLEL_LEVEL=1 \
    CMAKE_ARGS="-DQUANT_ENABLE_OPENMP=OFF" \
    python -IB -m pip wheel . --no-deps --wheel-dir "$dest" \
    --config-settings=build.targets=pyquant_pricer
"$dest/reader/bin/python" -IB -m pip install "$dest"/pyquant_pricer-*.whl
"$dest/reader/bin/python" -IB python/scripts/cibw_test_suite.py
"$dest/reader/bin/python" -IB python/examples/quote_precision.py --check
"$dest/reader/bin/python" -IB python/examples/portfolio_risk.py
"$dest/reader/bin/python" -IB python/examples/check_american_exercise.py
```

Open [the chart](https://mateobodon.github.io/quant-pricer-cpp/docs/images/implied-volatility.html)
at seven days. Check the first cent of time value at 15 days and
compare 14 days. At six decimal places and 25 days the displayed
upper limit should remain above 20%.
