"""Check a 64-step European call against its closed form, one seed at a time."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import subprocess
from pathlib import Path

# The one-year call has equal spot and strike, zero carry and no discount.
EXACT = 100 * math.erf(0.2 / (2 * math.sqrt(2)))
SEEDS = range(1, 17)


def run(cli: Path, sampler: str, order: str, seed: int) -> float:
    args = [
        str(cli),
        "mc",
        "100",
        "100",
        "0",
        "0",
        ".2",
        "1",
        "4096",
        str(seed),
        "1",
        sampler,
        order,
        "64",
        "--no_cv",
        "--threads=1",
        "--json",
    ]
    out = json.loads(subprocess.check_output(args, text=True))
    expected = {
        "paths": 4096,
        "seed": seed,
        "steps": 64,
        "threads": 1,
        "actual_threads": 1,
        "control_variate": False,
        "antithetic": 1,
        "bridge": order,
        "sampler": "prng" if sampler == "none" else "sobol_scrambled",
    }
    if sampler != "none":
        expected.update(
            digital_shift_seed=str(seed), std_error=None, ci_low=None, ci_high=None
        )
    if any(key not in out or out[key] != value for key, value in expected.items()):
        raise ValueError(
            "Unexpected sampling options. Rebuild quant_cli from this checkout."
        )
    if not math.isfinite(out["price"]):
        raise ValueError("The call estimate must be finite")
    return out["price"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, default=Path("build/quant_cli"))
    parser.add_argument(
        "--json", action="store_true", help="Include every run in seed order"
    )
    args = parser.parse_args()
    rows = []
    for sampler, name in (("none", "Pseudorandom"), ("scrambled", "Shifted Sobol")):
        for order, mapping in (("none", "Forward"), ("bb", "Bridge")):
            values = [run(args.cli.resolve(), sampler, order, seed) for seed in SEEDS]
            rms = math.sqrt(statistics.mean((x - EXACT) ** 2 for x in values))
            rows.append(
                dict(
                    method=name,
                    order=mapping,
                    mean=statistics.mean(values),
                    se=statistics.stdev(values) / math.sqrt(len(values)),
                    rmse=rms,
                    prices=values,
                )
            )
    if args.json:
        print(
            json.dumps(
                dict(exact=EXACT, seeds=list(SEEDS), cases=rows),
                indent=2,
                allow_nan=False,
            )
        )
        return
    print(
        f"European call worth {EXACT:.8f}. Each of 16 runs uses 4,096 antithetic pairs."
    )
    print(
        f"{'Method':16}{'Order':10}{'Mean':>13}{'SE of mean':>15}{'RMSE per run':>16}"
    )
    for r in rows:
        print(
            f"{r['method']:16}{r['order']:10}{r['mean']:13.7f}{r['se']:15.4g}{r['rmse']:16.4g}"
        )


if __name__ == "__main__":
    main()
