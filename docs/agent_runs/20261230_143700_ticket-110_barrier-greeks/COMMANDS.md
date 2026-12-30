# Reproducing the barrier calculations

Use a [development checkout](../../RUNBOOK.md) with the submodules,
Python 3.12, the reporting dependencies and pybind11 installed.
The macOS build used Apple clang 21 and one worker. The local build
used existing submodules and a separate build directory.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DFETCHCONTENT_FULLY_DISCONNECTED=ON \
  -DQUANT_ENABLE_OPENMP=OFF -DQUANT_ENABLE_PYBIND=ON \
  -Dpybind11_DIR="$(python -B -m pybind11 --cmakedir)" \
  -DPython3_EXECUTABLE="$(command -v python)" \
  -DCMAKE_INTERPROCEDURAL_OPTIMIZATION=OFF \
  -DCMAKE_CXX_FLAGS="-fno-modules" -DCMAKE_C_FLAGS="-fno-modules"
cmake --build build --target quant_cli unit_tests pyquant_pricer --parallel 1
ctest --test-dir build -L FAST --output-on-failure -j 1
```

Run the following on this checkout and on the
[previous revision](https://github.com/MateoBodon/quant-pricer-cpp/tree/ae464992d8dd806b745986b4f89f48a367a2bf34)
in separate directories. Omitting `--json` asks for the price alone.

```sh
for leg in in out; do
  for n in 201 1601; do
    build/quant_cli barrier pde put up "$leg" 100 105 120 0 .02 0 .25 1 \
      "$n" "$((n - 1))" 4 --json
  done
done
build/quant_cli barrier bs call up out 100 120 119.5 1 .05 0 .005 3.56
```

## Installed Python package

From an empty virtual environment, build a wheel and install it.
Use a new output directory containing only that wheel.

```sh
python -IB -m pip wheel . --no-deps --config-settings=build.targets=pyquant_pricer --wheel-dir wheels
python -IB -m pip install --no-compile wheels/pyquant_pricer*.whl
python -IB tests/test_python_barrier_fast.py
python -IB python/examples/barrier_put.py
python -IB python/examples/barrier_put.py --check
python -IB python/scripts/cibw_test_suite.py
```

The chart check needs the `docs/images` directory from the same
checkout. The [rebate comparison](../../Validation.md#barrier-rebates-and-grid-resolution)
gives the four grid resolutions for the first-hit calculation.
