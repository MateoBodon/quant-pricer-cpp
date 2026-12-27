# Run the regression

From the ticket branch with the pricing extension installed in Python 3.12,
run the following commands in the project root.

~~~sh
python -IB tests/test_fractional_vega.py -v
python -IB tests/test_zero_volatility_fast.py
~~~

An optional separate comparison uses the continuous-time Black calculator
in QuantLib 1.42.1. Run in the same environment with its Python bindings.

~~~python
import runpy
import numpy as np
import QuantLib as q

case = runpy.run_path("tests/test_fractional_vega.py")
rows = case["panel"]()
ref = []
for side, size, spot, strike, r, d, vol, t in rows:
    kind = q.Option.Call if side == 1 else q.Option.Put
    payoff = q.PlainVanillaPayoff(kind, strike)
    calc = q.BlackCalculator(payoff, spot * np.exp((r - d) * t),
                             vol * np.sqrt(t), np.exp(-r * t))
    ref.append(size * calc.vega(t))
actual = case["metrics"](rows)[:, 4]
np.testing.assert_allclose(actual, ref, rtol=1e-10, atol=1e-10, equal_nan=False)
~~~
