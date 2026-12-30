"""Certify the *stored polynomial* for the normal Mills ratio and its slopes.

Run with Python 3.11 or later. No compiled code or third-party packages are
needed. See docs/product/NORMAL_TAIL.md for the error argument.
"""

from __future__ import annotations

import math
from fractions import Fraction
from pathlib import Path

HEADER = Path(__file__).resolve().parents[1] / "src" / "mills.hpp"
SHIFT = Fraction(17, 4)


def coefficients() -> list[Fraction]:
    source = HEADER.read_text(encoding="utf-8")
    body = source.split("mills_q = {", 1)[1].split("};", 1)[0]
    values = [Fraction(float.fromhex(v)) for v in body.split(",") if v.strip()]
    if len(values) != 32:
        raise AssertionError("Expected the 32 coefficients of Q in ascending order")
    return values


def residual(q: list[Fraction]) -> list[Fraction]:
    """Power coefficients of P'(x) - x P(x) + 1 in z = 8/(x + 17/4) - 1."""
    # P=(1+z)Q, so xP=(8-B-Bz)Q and P'=-(1+z)^2 (Q+(1+z)Q')/8.
    out = [Fraction(1)] + [Fraction(0)] * (len(q) + 1)
    for n, term in enumerate(q):
        out[n] -= (8 - SHIFT) * term
        out[n + 1] += SHIFT * term
        for j, weight in enumerate((1, 2, 1)):
            out[n + j] -= (n + 1) * term * weight / 8
            if n:
                out[n - 1 + j] -= n * term * weight / 8
    return out


def chebyshev(power: list[Fraction]) -> list[Fraction]:
    """Expand cos(t)^n in cos(k t) by pairing opposite Fourier modes."""
    result = [Fraction(0)] * len(power)
    for n, value in enumerate(power):
        for j in range(n // 2 + 1):
            k = n - 2 * j
            result[k] += value * math.comb(n, j) * (2 if k else 1) / (2**n)
    return result


def test_mills_approximation() -> None:
    d = chebyshev(residual(coefficients()))
    # On [-1,1], |T_n| <= 1 and |T_n'| <= n^2.
    eta = sum(abs(c) for c in d)
    theta = sum(n * n * abs(c) for n, c in enumerate(d))
    bound = eta + Fraction(8, 9) * theta
    if eta >= Fraction(17, 10**17) or bound >= Fraction(45, 10**17):
        raise AssertionError(f"Approximation bounds exceeded: {eta}, {bound}")
    print(f"Ratio: {float(eta):.9g}. Divided difference: {float(bound):.9g}.")
    print("Relative error bounds for the approximation in exact arithmetic.")


if __name__ == "__main__":
    test_mills_approximation()
