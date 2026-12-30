"""Cross-check the C++ generator against SciPy's 64-bit Joe–Kuo directions.

Run python3 tests/check_sobol.py with NumPy, SciPy >= 1.9 and a C++20 compiler.
Only this independent check reads SciPy's private direction table. The 4,096-point
test uses the public random_base2 routine and also works without that attribute.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.stats import qmc

ROOT = Path(__file__).resolve().parents[1]
D = 64
BITS = 52
PROBE = r"""
#include "quant/qmc/sobol.hpp"
#include <array>
#include <cstdint>
#include <iostream>
int main() {
    quant::qmc::SobolSequence net(64);
    std::array<double,64> row{};
    auto emit=[&](std::uint64_t i) {
        net.generate(i,row.data());
        std::cout.write(reinterpret_cast<const char*>(row.data()),sizeof(double)*row.size());
    };
    for (std::uint64_t i=0;i<4096;++i)
        emit(i^(i>>1));  // SciPy emits points in Gray order.
    for (unsigned b=0;b<64;++b)
        emit(std::uint64_t{1}<<b);
}
"""


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp, "compare.cpp")
        source.write_text(PROBE)
        program = Path(tmp, "compare")
        subprocess.run(
            shlex.split(os.environ.get("CXX", "c++"))
            + [
                "-std=c++20",
                "-Iinclude",
                str(source),
                "src/qmc/sobol.cpp",
                "-o",
                str(program),
            ],
            cwd=ROOT,
            check=True,
        )
        output = subprocess.check_output([str(program)])
    points = np.frombuffer(output, dtype=np.float64).reshape(4096 + 64, D)
    assert np.all((points > 0) & (points < 1))
    cells = (points * (1 << BITS)).astype(np.uint64)
    np.testing.assert_array_equal(points, (cells.astype(float) + 0.5) / (1 << BITS))
    engine = qmc.Sobol(d=D, bits=64, scramble=False)
    reference = engine.random_base2(m=12)
    np.testing.assert_array_equal(
        cells[:4096], (reference * (1 << BITS)).astype(np.uint64)
    )
    print("4,096 points agree with SciPy in all 64 dimensions")
    directions = getattr(engine, "_sv", None)
    if directions is None:
        raise SystemExit(
            "SciPy direction table unavailable. Basis comparison incomplete."
        )
    assert directions.shape == (D, 64) and directions.dtype == np.uint64
    np.testing.assert_array_equal(cells[4096:], directions.T >> (64 - BITS))
    print("All 64 basis indices agree in every dimension at 52-bit precision")


if __name__ == "__main__":
    main()
