# Reproducing the checks

Use a full checkout with submodules, CMake, a C++20 compiler and
Python 3.12. The native comparison used pybind11 3.1.0, NumPy 2.5.5
and one OpenMP thread. The control regressions ran before and after
the first fix. The two schedule regressions ran before and after the
second fix. For the wheel checks, install from source into an isolated
environment and run the examples in the README.

```sh
python3.12 -m venv env
. env/bin/activate
python -m pip install pybind11==3.1.0 numpy==2.5.5
pybind=$(python -IB -m pybind11 --cmakedir)
export OMP_NUM_THREADS=1
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DQUANT_ENABLE_PYBIND=ON \
  -Dpybind11_DIR="$pybind" -DPython3_EXECUTABLE="$PWD/env/bin/python" \
  -DPython_EXECUTABLE="$PWD/env/bin/python" -DPYTHON_EXECUTABLE="$PWD/env/bin/python"
cmake --build build --target unit_tests quant_cli pyquant_pricer -j1
build/unit_tests --gtest_filter='Barrier.*KnockOut*'
build/unit_tests --gtest_filter='Barrier.InitialKnockInUsesSchedules:Barrier.KnockOutRebateDiscountsOnlyThroughCrossingStep'
build/unit_tests --gtest_filter='Barrier.*:BarrierMC.*'
build/unit_tests --gtest_filter='BlackScholes*:PortfolioRisk.*:AmericanFast.*:Barrier.*'
build/unit_tests --gtest_filter='PDE.*:Barrier.*:BarrierMC.*'
```

For a before-and-after comparison, apply the new
[tests](../../../tests/test_barrier.cpp) to
[998539ea](https://github.com/MateoBodon/quant-pricer-cpp/tree/998539ea0b285ec104190634fac7ee3f84210f00)
in an isolated checkout. The first filter should fail there. Use
the current source in a separate checkout for the remaining checks.

## Price checks

```sh
build/quant_cli barrier mc call up out 100 115 110 0 0.03 0.01 0.2 1 2048 17 1 none none 4 --json --cv
build/quant_cli barrier mc put down out 100 85 90 0 0.03 0.01 0.2 1 2048 17 1 none none 4 --json --cv
build/quant_cli bs 98 100 0.05 0.01 0 1 call --json
build/quant_cli bs 99 100 0.05 0.01 0 1 call --json
build/quant_cli american binomial put 100 125 0.22314355131420976 0 0.6931471805599453 2 2 --json
```

The [validation guide](../../Validation.md#knock-out-calls-and-the-stock-control)
contains the down-and-out replay. The [portfolio example](../../product/DERIVATIVES_SYSTEM_HUB.md)
provides the three positions and the shock.

## Python and C++ interfaces

The local checks exposed the built extension to an isolated Python
environment. To use the installed package instead, install the same
source with `python -m pip install .` before running the examples.

```sh
python -IB python/examples/portfolio_risk.py
python -IB python/examples/check_american_exercise.py
python -IB python/examples/quickstart.py
python -IB tests/test_python_heston_batch_docs_fast.py
python -IB tests/test_zero_volatility_fast.py
python -IB tests/test_fractional_vega.py
python -IB tests/test_python_american_fast.py
python -IB tests/test_python_release_candidate_fast.py
```

The C++ consumer used the built library and proposed headers in a
local prefix. The equivalent commands for a complete build are in the
[build guide](../../RUNBOOK.md#link-from-cmake).

With the [developer dependencies](../../RUNBOOK.md) and NumPy 2 installed,
the optional command below demonstrates the standalone script's price
error. It reads no option files and writes no reports.

```sh
python -IB python/examples/quickstart.py --diagnose-calibration
```

## Documentation

```sh
doxygen Doxyfile
pandoc -f gfm -t html5 --wrap=none --no-highlight README.md
python -B tests/test_docs_sanity_fast.py
```

The local build limited Doxygen to a single worker. For the hosted
layout preview, copy `docs/images` to `docs/html/docs/images` and
apply the [Pages base and commit link](../../../.github/workflows/docs-pages.yml).
The Markdown previews used the same Pandoc settings as the README.
