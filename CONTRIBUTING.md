# Contributing to quant-pricer-cpp

Start with a case whose answer you know. For example, a two-step put
can be worth more than either immediate exercise or holding to expiry.
[The worked example](docs/product/AMERICAN_EXERCISE.md) gives the
stopping rule and both comparisons.

## Build and test

Use a fresh checkout with submodules, CMake and a C++20 compiler.
The [README](README.md) gives the shorter Python check against a fixed
source revision. For development on your own branch, use the current
tree, including the scripts, tests and regression inputs.

```sh
git submodule update --init --recursive
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
  -DPython3_EXECUTABLE="$(command -v python)"
cmake --build build --target unit_tests quant_cli
ctest --test-dir build -L FAST --output-on-failure
```

Use a build directory outside any existing build when changing the
compiler or OpenMP settings. To include the Python binding
checks, install `pybind11`, append `-DQUANT_ENABLE_PYBIND=ON` and
`-Dpybind11_DIR="$(python -m pybind11 --cmakedir)"` to the CMake
configuration command and build the `pyquant_pricer` target too.
The [validation guide](docs/Validation.md) covers the installed package.
The FAST checks use local inputs. Leave account-dependent tests disabled.

## Keep the evidence reproducible

Run `python tests/test_data_policy_fast.py` after changing a data reader.
The [frozen regression checks](data/regression/README.md) keep sample
inputs separate from new outputs. Never commit restricted data.

The full reproduction script replaces generated files under
`docs/artifacts`. Reserve it for a deliberate refresh in a disposable
checkout. Preserve the previous manifest and measurements for comparison.
The [results guide](docs/Results.md) explains what the published records
can support.

## Propose a change

Keep headers self-contained and prefer explicit conversions. Add a test
that fails on the old behavior. For a timing claim, hold the workload,
host and build settings fixed and report the spread of repeated runs.
Run `pre-commit run --files` followed by the changed filenames to apply
the configured formatters. Review their edits before committing.

Describe the affected contract, give the commands you ran and report
failures and skips. The [repository instructions](AGENTS.md) cover the
branch name, run record and changelog.
