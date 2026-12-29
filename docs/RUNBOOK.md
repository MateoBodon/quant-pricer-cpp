# Building and testing quant-pricer-cpp

<a name="runbook"></a>

For a first price, follow the [README](../README.md). To link the
library from another C++ project or run the full test suite, use a
full checkout with its submodules. The instructions below use a POSIX
shell, Python 3.12, a C++20 compiler and CMake 3.20 or later for the
consumer example.

## Setup

Start at the repository root. If you used the sparse checkout from the
README, run `git sparse-checkout disable` first to bring in the scripts,
tests and examples used below.

```sh
git submodule update --init --recursive
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

## Build

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DPython3_EXECUTABLE="$(command -v python)" \
  -DQUANT_ENABLE_OPENMP=OFF
cmake --build build --target unit_tests quant_cli -j 1
```

For an installed Python extension, run `python -m pip install .`
in the activated environment. For binding tests in CTest instead,
install `pybind11`, add `-DQUANT_ENABLE_PYBIND=ON` and
`-Dpybind11_DIR="$(python -m pybind11 --cmakedir)"` to the CMake
configuration and build the `pyquant_pricer` target too.

## Link from CMake

Install the C++ component into a local directory and point the
[consumer project](../examples/consumer-cmake/CMakeLists.txt) at it.

```sh
cmake --install build --prefix "$PWD/build/prefix" --component cpp
cmake -S examples/consumer-cmake -B build/consumer \
  -DCMAKE_PREFIX_PATH="$PWD/build/prefix"
cmake --build build/consumer
build/consumer/probe
```

The [example](../examples/consumer-cmake/main.cpp) prices a one-year
European call with spot and strike 100, a 3% rate, a 1% yield and
20% volatility. Expect `8.82732`. In your own CMake project, use
`find_package(quant-pricer CONFIG REQUIRED)` and link
`quant_pricer::quant_pricer`. The example uses its shorter alias
`quant_pricer`.

## Test

```sh
ctest --test-dir build -L FAST --output-on-failure
```

The [validation guide](Validation.md) gives smaller checks for pricing
formulas and exercise decisions. The FAST suite uses local inputs.
The separate MARKET tests require appropriate access. No market-data
account is needed for the examples here.

For memory and undefined behavior checks on supported compilers, configure
a separate directory with `-DQUANT_ENABLE_SANITIZERS=ON` and OpenMP off.

<a name="wrds-real-data-export-ax162-s--worker_default"></a>

<a name="wrds-sample-pipeline"></a>

<a name="reproduce-fast--sample"></a>

## Reproduce the archived workflow

The following command replaces generated results. Use a disposable
full checkout with the original reports preserved elsewhere.

```sh
REPRO_FAST=1 WRDS_USE_SAMPLE=1 ./scripts/reproduce_all.sh
```

The sample uses model inputs. It exercises the reporting code without
providing evidence of market fit. The [frozen inputs](../data/regression/README.md)
remain separate from new runs. A current build can legitimately produce
different numbers from an older revision. Use the [results guide](Results.md)
to compare like workloads.

## Common troubleshooting

- **Missing submodule.** Check `git submodule status`. Initialize missing
  dependencies before configuring CMake again.
- **Python loads an older build.** Run
  `python -IB -c "import pyquant_pricer as q; print(q.__file__)"`.
  Check that the path belongs to the active environment. Reinstall from
  the intended commit. The extension still reports version 0.4.0 after
  several source corrections.
- **Wrong compiler or Python interpreter.** Pick an unused build
  directory and configure it with the intended tools. A CMake cache
  retains the original choices.
