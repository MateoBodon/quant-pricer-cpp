# Contributing to quant-pricer-cpp

Start with a contract whose answer you can establish independently.
A call with a knock-out barrier below its strike cannot finish in the
money without first hitting the barrier, provided the stock starts
below the barrier and the paths are continuous. With a zero rebate the
price must be zero. A [regression test](tests/test_barrier.cpp) based
on that fact needs no estimate of sampling error.

## Build and test

The [README](README.md) gives a sparse checkout for the pricing
examples. For development use a full checkout, including the tests,
scripts, submodules and regression inputs. The [build guide](docs/RUNBOOK.md)
covers prerequisites, the C++ consumer example and optional Python
bindings.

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

Use a fresh build directory after changing the compiler, Python
interpreter or OpenMP settings. The FAST tests use local inputs.
Leave the separate account-dependent tests disabled.

## Keep the evidence reproducible

Add a failing case before changing a solver. For a simulation, check
both the estimated value and the unit used to compute its standard
error. For a timing comparison, hold the workload, host and build
settings fixed. Report the spread across runs and any difference in
the outputs each method produces.

Run `python tests/test_data_policy_fast.py` after changing a data reader.
Keep [frozen regression inputs](data/regression/README.md) separate from
new outputs. Never commit restricted data or credentials.

The full reproduction script replaces generated files under
`docs/artifacts`. Run it only for a deliberate refresh in a disposable
checkout. Preserve the original measurements and manifest for comparison.

## Propose a change

Keep headers self-contained and prefer explicit conversions. Run
`pre-commit run --files` followed by the changed filenames. Inspect
the edits before committing. For guide changes, build `doxygen Doxyfile`
and open `docs/html/index.html`.

Describe the affected contract, give the commands you ran and report
failures and skips. The [repository instructions](AGENTS.md) cover the
branch name, run record and changelog.
