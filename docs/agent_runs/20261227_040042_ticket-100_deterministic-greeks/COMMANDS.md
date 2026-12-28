# Offline verification on Apple arm64

Run these blocks in order in one Bash shell from a fresh parent directory.
Supply two isolated source trees, `base` at v0.4.0
(`2ad88e973293d0d4789804eca2f2a403c77eb28c`) and a Git checkout
`candidate` with this patch applied. Neither should contain a build.
Both need the populated GoogleTest, Benchmark and PCG submodules pinned
by that commit. Use two existing CPython 3.12.2 environments on the same
host. The development environment has `requirements-dev.txt` with NumPy
2.5.0 and QuantLib 1.42.1. The builder has pip 26.1.2, scikit-build-core
1.0.3 and pybind11 3.0.4. Set the three paths below for your machine.
The run used CMake 4.1.2 and Apple clang 21.

```bash
set -euo pipefail
py=/path/to/dev-venv/bin/python
buildpy=/path/to/builder-venv/bin/python
omp=/path/to/libomp
mkdir -p log
export PATH="$(dirname "$py"):$PATH"
export PIP_NO_INDEX=1 PIP_NO_CACHE_DIR=1 PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export WRDS_USE_SAMPLE=1 WRDS_ENABLED=0 OMP_NUM_THREADS=1 CMAKE_BUILD_PARALLEL_LEVEL=2
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
unset PYTHONPATH QUANT_CLI_PATH
pybind11_DIR="$("$buildpy" -I -m pybind11 --cmakedir)"
export pybind11_DIR
test -f "$pybind11_DIR/pybind11Config.cmake"
for src in base candidate; do
    test -f "$src/external/googletest/CMakeLists.txt"
    test -f "$src/external/benchmark/CMakeLists.txt"
    test -f "$src/external/pcg/include/pcg_random.hpp"
done
"$py" -I -c 'import numpy, QuantLib; assert (numpy.__version__, QuantLib.__version__) == ("2.5.0", "1.42.1")'
```

## Native regressions and FAST

The two baseline failures are intentional. Check their actual diagnostics
before interpreting the comparison.

```bash
common=(-DCMAKE_BUILD_TYPE=Release -DQUANT_ENABLE_PYBIND=ON -DPython3_EXECUTABLE="$py")
cmake -S base -B build-base "${common[@]}" -DQUANT_ENABLE_OPENMP=OFF
cmake --build build-base --target pyquant_pricer -j 2
"$py" base/tests/test_python_portfolio_risk_fast.py --module-dir build-base/python --json-out log/base-quantlib.json
if "$py" candidate/tests/test_zero_volatility_fast.py --module-dir build-base/python --json-out log/base-zero.json; then
    echo "Expected baseline mismatches" >&2
    exit 1
fi
"$py" -c 'import json; d=json.load(open("log/base-zero.json")); assert (d["failed_positions"], d["failed_tie_positions"]) == (280, 32)'
cmake -S candidate -B build "${common[@]}" -DQUANT_ENABLE_OPENMP=OFF
cmake --build build -j 2
clang++ -std=c++20 -O3 -Ibase/include -Ibase/external/googletest/googletest/include candidate/tests/test_black_scholes.cpp build-base/libquant_pricer.a build/lib/libgtest_main.a build/lib/libgtest.a -o build-base/diagnostics
if build-base/diagnostics >log/native-baseline.log; then
    echo "Expected baseline failures" >&2
    exit 1
fi
grep '4 FAILED TESTS' log/native-baseline.log
build/unit_tests --gtest_filter='BlackScholes*:*PortfolioRisk*'
"$py" candidate/tests/test_zero_volatility_fast.py --module-dir build/python --json-out log/rc-zero.json
"$py" candidate/tests/test_python_portfolio_risk_fast.py --module-dir build/python --json-out log/rc-quantlib.json
export PYTHONPATH="$PWD/build/python" QUANT_CLI_PATH="$PWD/build/quant_cli"
ctest --test-dir build -L FAST --output-on-failure
export PYTHONPATH="$PWD/build-omp/python" QUANT_CLI_PATH="$PWD/build-omp/quant_cli"
cmake -S candidate -B build-omp "${common[@]}" -DOpenMP_CXX_FLAGS="-Xclang -fopenmp -I$omp/include" -DOpenMP_CXX_LIB_NAMES=omp -DOpenMP_omp_LIBRARY="$omp/lib/libomp.dylib"
cmake --build build-omp -j 2
ctest --test-dir build-omp -L FAST --output-on-failure
git -C candidate diff --exit-code HEAD -- docs/artifacts
```

## Installed wheel

Use a fresh copy of the patched sources. The recorded run reapplied the
patch to a fresh source archive and populated the same submodules. Copying
the isolated source tree below gives the same inputs. Link just the two
local runtime packages into a new environment, then verify imports. The
links depend on the local development environment and belong only to
this test. Do not distribute the unversioned test build.

```bash
unset PYTHONPATH QUANT_CLI_PATH
test ! -e replay && test ! -e wheel-env && test ! -e wheels || exit 1
cp -R candidate replay
mkdir wheels
"$buildpy" -m pip wheel --no-build-isolation --no-deps --no-index --wheel-dir wheels ./replay
"$py" -m venv --without-pip wheel-env
bin="$PWD/wheel-env/bin/python"
site="$("$bin" -I -c 'import sysconfig; print(sysconfig.get_path("platlib"))')"
"$buildpy" -m pip install --no-compile --no-deps --no-index --target "$site" wheels/*.whl
for dep in numpy QuantLib; do
    pkg="$("$py" -I -c "import $dep; print($dep.__path__[0])")"
    ln -s "$pkg" "$site/$dep"
done
"$bin" -I - <<'PY'
from pathlib import Path
import sys
import numpy, QuantLib, pyquant_pricer as qp
assert Path(qp.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
assert (numpy.__version__, QuantLib.__version__) == ("2.5.0", "1.42.1")
print(qp.__file__, qp.__version__)
PY
"$bin" -I replay/python/examples/portfolio_risk.py
"$bin" -I replay/tests/test_zero_volatility_fast.py --module-dir "$site" --json-out log/wheel-zero.json
"$bin" -I replay/tests/test_python_portfolio_risk_fast.py --module-dir "$site" --json-out log/wheel-quantlib.json
"$bin" -I replay/python/scripts/cibw_test_suite.py
```
