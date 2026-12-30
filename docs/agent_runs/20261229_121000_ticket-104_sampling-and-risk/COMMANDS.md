# Reproducing the numerical checks

The commands below use repository-relative paths. Local verification
used a bounded export of the source at `99dd95b0` with the changes
in this ticket, the recorded submodule revisions, Apple Clang 21
and Python 3.12. The separate release and interval checks used the
unchanged wheel workflow and interval CSV from the same revision.
Use a checkout with submodules and the [development environment](../../RUNBOOK.md)
for a replay.

## Native prices

```sh
export OMP_NUM_THREADS=1
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DQUANT_ENABLE_OPENMP=OFF \
    -DQUANT_ENABLE_PYBIND=ON -Dpybind11_DIR="$(python -m pybind11 --cmakedir)" \
    -DPython3_EXECUTABLE="$(command -v python)"
cmake --build build --target unit_tests quant_cli bench_mc bench_pde pyquant_pricer -j1
build/unit_tests --gtest_filter='-*Slow.*:Heston*'
build/unit_tests --gtest_filter='MonteCarloSlow.*'
python -IB tests/test_cli_fast.py --quant-cli "$PWD/build/quant_cli"
python -IB tests/check_sobol.py
python -IB python/examples/sobol_call.py --json
bash scripts/demo.sh --commands
```

The first filter selects ordinary tests outside the Heston suites.
The second selects the longer Monte Carlo checks.

## Comparing revisions

For a direct comparison, load the Python extension from each build
in a separate interpreter. Revision `99dd95b0` lacks a switch to turn
off the stock control in the vanilla CLI. Both Python versions expose
the setting. This calculation prints 6926.724793 on the earlier source
and 7.982060 on the corrected build, rounded to six decimals.

```python
import pyquant_pricer as qp

p = qp.McParams()
p.spot = p.strike = 100
p.rate = p.dividend = 0
p.vol, p.time = .2, 1
p.num_steps, p.num_paths, p.seed = 64, 4096, 17
p.antithetic, p.control_variate = True, False
p.qmc = qp.McSampler.Sobol
p.bridge = getattr(qp.McBridge, "None")
print(qp.mc_european_call(p).estimate.value)
```

Run the next three commands on both builds. The earlier Asian CLI
required an extra argument even when the inputs were complete.
Repeating `--json` satisfies that check without disabling the
control. The corrected CLI accepts a single `--json`.

```sh
build/quant_cli asian arith fixed 100 100 0 0 .2 1 64 1 17 --json --json
build/quant_cli mc 100 100 0 0 .2 .0001 64 17 1 none --greeks --json
build/quant_cli mc 100 100 0 0 .2 .0001 65536 17 1 none --greeks --json
```

For the parallel check, build in `build-omp` with
`-DQUANT_ENABLE_OPENMP=ON` and the local OpenMP headers and runtime.
Confirm CMake enabled OpenMP. The [runbook](../../RUNBOOK.md#timing-and-sampling-error)
explains how to check the worker count.

```sh
export OMP_NUM_THREADS=2 OMP_THREAD_LIMIT=2 OMP_DYNAMIC=FALSE
build-omp/unit_tests --gtest_filter='MonteCarlo*:Barrier*:Rng*:Asian*:Risk*:Lookback*:TermStructures*:Piecewise*'
python -IB tests/test_cli_fast.py --quant-cli "$PWD/build-omp/quant_cli"
```

## Installed Python extension

Build a wheel into an empty directory and install it in a fresh
environment. The first group needs the runtime dependencies. For the
second group install the development dependencies and QuantLib.
The portfolio check used QuantLib 1.42.1.

```sh
python -m pip wheel . --no-deps --wheel-dir build/wheel
python -m pip install build/wheel/*.whl
python -IB python/examples/portfolio_risk.py
python -IB python/examples/check_american_exercise.py
python -IB tests/test_zero_volatility_fast.py
python -IB python/scripts/cibw_test_suite.py
```

```sh
module=$(python -IB -c 'import pyquant_pricer as qp, pathlib; print(pathlib.Path(qp.__file__).parent)')
python -IB tests/test_python_portfolio_risk_fast.py --module-dir "$module"
python -B tests/test_python_american_fast.py
python -B tests/test_fractional_vega.py
python -B tests/test_python_release_candidate_fast.py
python -B tests/test_python_heston_batch_docs_fast.py
python -B tests/test_var_report_fast.py
python -B tests/test_greeks_reliability_fast.py
python -B tests/test_qmc_fast.py
python -B tests/test_benchmark_protocol_fast.py
python -B tests/test_docs_sanity_fast.py
python -B tests/test_data_policy_fast.py
```

## Benchmark output

These short runs exercise the output format. The plotting and
summary scripts read the files from a private working directory
during verification. For a longer run and the manifest commands,
see [timing and sampling error](../../RUNBOOK.md#timing-and-sampling-error).

```sh
build/bench_mc --benchmark_min_time=0.01s --benchmark_repetitions=1 \
    --benchmark_out=build/mc104.json --benchmark_out_format=json
build/bench_pde --benchmark_min_time=0.01s --benchmark_repetitions=1 \
    --benchmark_out=build/pde104.json --benchmark_out_format=json
```
