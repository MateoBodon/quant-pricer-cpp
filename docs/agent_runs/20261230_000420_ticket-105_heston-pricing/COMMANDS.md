# Reproducing the Heston checks

Start in a checkout with submodules and a fresh Python 3.12
environment. The commands use repository-relative paths. The local
run used Apple Clang 21, Python 3.12.2 and OpenMP off. Build files,
the installed wheel and the diagnostic CSVs stayed outside the
tracked files. The tests use model inputs and a locally built wheel.

## Build the native and Python entry points

```sh
export OMP_NUM_THREADS=1
export CMAKE_BUILD_PARALLEL_LEVEL=1
python -m pip install pybind11
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
    -DQUANT_ENABLE_OPENMP=OFF -DQUANT_ENABLE_PYBIND=ON \
    -Dpybind11_DIR="$(python -m pybind11 --cmakedir)" \
    -DPython3_EXECUTABLE="$(command -v python)"
cmake --build build --target quant_cli unit_tests -j1
build/unit_tests --gtest_filter='HestonAnalytic.*:HestonMc.*'
python -IB tests/test_cli_fast.py --quant-cli build/quant_cli
CMAKE_ARGS="-DQUANT_ENABLE_OPENMP=OFF" \
    python -m pip wheel . --no-deps --wheel-dir build/wheel
```

Install that wheel in a separate, empty environment. The first
group uses only the extension and NumPy. The remaining commands
also need the dependencies in `requirements-artifacts.txt`.

```sh
python -m pip install numpy build/wheel/pyquant_pricer-*.whl
python -IB python/scripts/cibw_test_suite.py
python -m pip install -r requirements-artifacts.txt QuantLib==1.42.1
python -IB python/examples/quickstart.py --diagnose-calibration
python -IB python/examples/check_heston.py
python -IB python/examples/check_heston.py --json >build/prices.json
python -IB tests/test_heston_numerics_fast.py -v
python -IB tests/test_var_report_fast.py
```

The [calibration guide](../../../data/README.md) describes a full
fit. For a short check on model inputs, use a new output directory.

```sh
python scripts/calibrate_heston.py \
    --input data/samples/spx_20240614_sample.csv \
    --fast --output-dir build/fit --skip-manifest
```

## Compare the same seeds

Run the [three-method comparison](../../Validation.md#the-size-of-a-time-step)
first. In each pair below, the two estimates use the same contract,
seed and time grid. Repeat the calculation separately for each
contract to reproduce the [squared error differences](RESULTS.md#the-effect-of-the-variance-update).

```python
import csv
from collections import defaultdict
from math import sqrt
from statistics import mean, stdev

errors = defaultdict(dict)
with open("build/heston/runs.csv", newline="") as rows:
    for row in csv.DictReader(rows):
        if row["steps"] == "64":
            key = row["scenario"], row["scheme"]
            seed = int(row["seed"])
            assert seed not in errors[key]
            errors[key][seed] = float(row["price_error"])

seeds = set(range(2025, 2041))
for name in ("base", "high_volvol", "near_feller"):
    qe = errors[name, "qe"]
    ft = errors[name, "full-truncation"]
    assert set(qe) == set(ft) == seeds
    d = [qe[i]**2 - ft[i]**2 for i in sorted(seeds)]
    print(name, mean(d), stdev(d) / sqrt(len(d)))
```

## Check the six-month reference

The low initial variance case illustrates two different sources of
error in a cosine expansion. This diagnostic uses 180 days on
Actual/360 for an exact half-year, separately from the Actual/365
Fixed grid in `check_heston.py`. It prints differences against the
adaptive reference in price units.

```python
import QuantLib as ql

start = ql.Date(2, 3, 2026)
ql.Settings.instance().evaluationDate = start

def curve(rate):
    return ql.YieldTermStructureHandle(
        ql.FlatForward(start, rate, ql.Actual360(), ql.Continuous)
    )

stock = ql.QuoteHandle(ql.SimpleQuote(100.0))
process = ql.HestonProcess(
    curve(.01), curve(0), stock, .01, .35, .04, .9, -.3
)
model = ql.HestonModel(process)
option = ql.VanillaOption(
    ql.PlainVanillaPayoff(ql.Option.Call, 100.0),
    ql.EuropeanExercise(start + 180),
)

def price(engine):
    option.setPricingEngine(engine)
    return option.NPV()

ref = price(ql.AnalyticHestonEngine(model, 1e-11, 100000))
print(ref, price(ql.ExponentialFittingHestonEngine(model)) - ref)
for width in (20, 40, 80, 160):
    for n in (4096, 16384, 65536):
        delta = price(ql.COSHestonEngine(model, width, n)) - ref
        print(width, n, delta)
```

At width 20, simply adding terms barely changes the answer. With
a very wide interval, too few terms can again make the result
worse. The [checks](TESTS.md#sensitivity-of-the-simulation-reference)
give both comparisons.
