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
cmake --build build --target unit_tests quant_cli asian_samples -j 1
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

## Check a Heston installation

With the extension and developer packages installed, compare one
price from the standalone calibration script with the library and
an independent reference.

```sh
python -IB python/examples/quickstart.py --diagnose-calibration
build/unit_tests --gtest_filter='HestonAnalytic.*:HestonMc.*'
```

The three prices should round to **7.6884163001**. If the installed
extension comes from an earlier build, reinstall from this checkout.
The [curve and simulation checks](Validation.md#heston-prices-and-simulation-error)
cover short expiries and alternative treatments of negative variance.
The [calibration guide](../data/README.md) describes parameter limits
and the differences between full and fast fits. To compare dates,
[fit the surfaces together](../data/README.md#fit-several-dates)
and keep the starting points fixed. Use the CSV to locate the
parameters and residuals for each date.

## Timing and sampling error

After building `quant_cli`, run `bash scripts/demo.sh --commands`.
The walkthrough gives each sampler the same total number of pairs
and reports the uncertainty it can estimate. It writes no files.
For a comparison with a known option price, run
`python -IB python/examples/sobol_call.py --json`.

For a reproducible PCG64 stream, use one worker. On the same toolchain,
this command uses the same draws with or without OpenMP.

```sh
build/quant_cli mc 100 100 0 0 .2 1 64 17 1 none none 1 --rng=pcg64 --threads=1 --json
```

For vanilla and barrier Monte Carlo, `threads` is the configured maximum
(one in a serial build). The CLI caps the requested number at
`OMP_THREAD_LIMIT` when set to a positive integer. The runtime can
supply fewer workers.
`actual_threads` records the simulation team size, or zero for a direct
solution. `greeks_actual_threads` records the separate Greeks run.
With multiple workers, PCG64 assigns each worker a different starting
seed. Changing the team size can change the estimate. The counter
sampler indexes draws by path, though summation order can still affect
rounding.

### Timing the native solvers

A one-thread run has no scaling curve. If you reuse a directory
from a multithreaded run, an old curve can look like a new result.
Keep the two timing files, report and manifest together in a fresh
directory for each run. The following commands print its location.

Use a configured build in a full checkout with the Python dependencies
installed. Keep the raw files private. They can contain the host name
and local paths.

```sh
(
    set -eu
    cmake --build build --target bench_mc bench_pde -j 1
    run=$(mktemp -d "$PWD/build/measurements.XXXXXX")
    printf 'Measurements in %s\n' "$run"
    export QUANT_MANIFEST_PATH="$run/manifest.json"
    for name in bench_mc bench_pde
    do
        "build/$name" --benchmark_min_time=0.05s --benchmark_repetitions=1 \
            --benchmark_out="$run/$name.json" --benchmark_out_format=json
    done
    python scripts/generate_bench_artifacts.py \
        --mc-json "$run/bench_mc.json" --pde-json "$run/bench_pde.json" \
        --out-dir "$run"
)
```

The report writer refuses a directory that already holds benchmark
tables, charts or other raw runs. If one of the commands fails, keep
any files it produced and start again in a new directory.

- `bench_mc_pairs.csv` measures antithetic pairs per second on a
  one-step European call. An OpenMP build requests one, two, four
  and eight threads. Without OpenMP only the one-thread case runs.
- `bench_mc_replicates.csv` holds the sample size fixed. Each
  estimated price averages 16 runs of 4,096 pairs on one thread.
  The elapsed time covers all 16 runs. Their standard deviation
  divided by four estimates the standard error of the mean.
  The [Asian price check](Asian.md) compares the
  64-fixing estimates with bounds computed without sampling.
- The finite-difference check compares the timed call prices with
  the errors recorded on the same grids. The American put benchmark
  records the number of solver iterations separately from the number
  of times the timing harness invokes it.

For each case, Google Benchmark can repeat a timed calculation to
measure its duration. It reuses the same seeds. Those repetitions
provide no additional evidence about sampling error.

<a name="wrds-real-data-export-ax162-s--worker_default"></a>

<a name="wrds-sample-pipeline"></a>

<a name="reproduce-fast--sample"></a>

## Reproduce the archived workflow

The following command replaces generated results. Use a disposable
full checkout with the original reports preserved elsewhere.
If you set `CLEAN_ARTIFACTS=0`, the driver stops before the build
when `docs/artifacts/bench` still contains earlier results.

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
