# Reproduce the source checks

The [README](../../../README.md) gives a sparse checkout and the reader commands. Its pinned implementation is `e1eefdd32fd92a37b040dff6fec37b514e90b62e`. The native reference and test inputs reside in [test_black_scholes.cpp](../../../tests/test_black_scholes.cpp).

## Recalculate the five reference values

Use Python's standard library. Convert each binary64 literal directly to a decimal to keep the actual inputs, especially the nearly cancelling products in the last two rows.

```python
from decimal import Decimal, localcontext

with localcontext() as ctx:
    ctx.prec = 90
    s = Decimal(1e308)
    for raw in [
        (9.5e307, 2, 1.99, 0.01),
        (9.5e307, -2, -1.99, 0.01),
        (8e307, 2, 1.99, 0.01),
        (9e307, 3, 2.7, 1e-40),
        (5e307, 4, 2, 1e-20),
    ]:
        k, r, q, t = map(Decimal, raw)
        a, b = s * (-q*t).exp(), k * (-r*t).exp()
        assert a > b
        print(float(q*a - r*b))
```

## Check the installed wheel

From the repository root with submodules present and the wheel installed in a fresh environment, run

```bash
python python/scripts/cibw_test_suite.py
python tests/test_python_heston_batch_ci_config_fast.py -v
python tests/test_python_heston_batch_docs_fast.py -v
```

For the separate QuantLib checks, install the bindings in that environment and run `python tests/test_python_portfolio_risk_fast.py` with `--module-dir` pointing to the installed extension's directory and `--json-out` in scratch space. The [fractional comparison](../20261227_054837_ticket-100_fractional-vega/COMMANDS.md) specifies the continuous-time reference.

## Full local FAST configuration

Use a checkout with the testing fixtures and optional Python dependencies. Configure a Release build with `QUANT_ENABLE_PYBIND=ON` and OpenMP available to the compiler. Build `unit_tests`, `quant_cli` and `pyquant_pricer`. Run `ctest --test-dir build -L FAST --output-on-failure`. The sparse reader checkout is for the smaller demonstration.

For the API reference, run `doxygen Doxyfile`. The local review mirrored the Pages base path and image copy in a separate output directory.
