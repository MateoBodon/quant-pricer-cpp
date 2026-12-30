#!/usr/bin/env bash
# Run after building quant_cli as described in docs/RUNBOOK.md. No files are written.
set -euo pipefail
export OMP_NUM_THREADS=1 OMP_DYNAMIC=FALSE

exec python3 -I -B -S - "${BASH_SOURCE[0]}" "$@" <<'PY'
import argparse
import json
import math
import os
from pathlib import Path
import shlex
from statistics import mean, stdev
import subprocess
import sys

script = Path(sys.argv[1]).resolve()
parser = argparse.ArgumentParser(
    prog="scripts/demo.sh",
    description="Price a call and see which simulations can estimate sampling error.",
)
parser.add_argument("--commands", action="store_true", help="show each CLI command on stderr")
parser.add_argument("cli", nargs="?", type=Path, help="path to a built quant_cli")
options = parser.parse_args(sys.argv[2:])
cli = options.cli
if cli is None:
    build = script.parent.parent / "build"
    candidates = (root / config / name
                  for root in (build, build / "demo")
                  for config in ("", "Release")
                  for name in ("quant_cli", "quant_cli.exe"))
    cli = next((p for p in candidates if p.is_file() and os.access(p, os.X_OK)), None)
if cli is None or not cli.is_file() or not os.access(cli, os.X_OK):
    parser.error("Build quant_cli first (docs/RUNBOOK.md) or pass its executable path.")


def price(*args):
    command = [str(cli.absolute()), *map(str, args), "--json"]
    if options.commands:
        print(shlex.join(command), file=sys.stderr)
    try:
        result = json.loads(subprocess.check_output(command))
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        raise SystemExit(f"quant_cli failed: {error}") from None
    if not isinstance(result, dict) or not finite(result.get("price")):
        raise SystemExit("Expected a finite price from quant_cli.")
    return result


def finite(value):
    return type(value) in (float, int) and math.isfinite(value)


# All three estimates use the same number of antithetic pairs. Powers of
# two preserve complete Sobol nets, including after splitting the budget.
contract = (100, 105, 0.03, 0.01, 0.25, 0.75)
pairs, seed, shifts = 2**18, 424242, 8
reference = price("bs", *contract, "call")


def simulate(mode, count, run_seed):
    flags = ["--rng=counter"] if mode == "none" else []
    row = price("mc", *contract, count, run_seed, 1, mode, "none", 1, *flags)
    expected = "prng" if mode == "none" else mode
    if (row.get("sampler") != expected or row.get("antithetic") != 1
            or row.get("paths") != count or row.get("seed") != run_seed
            or row.get("control_variate") is not True):
        raise SystemExit("Unexpected Monte Carlo settings. Rebuild quant_cli from this checkout.")
    if mode == "none":
        if row.get("rng") != "counter" or not finite(row.get("std_error")) or row["std_error"] <= 0:
            raise SystemExit("Expected a positive standard error from the counter sampler.")
    else:
        fields = ("std_error", "ci_low", "ci_high")
        if any(field not in row or row[field] is not None for field in fields):
            raise SystemExit("A single Sobol net cannot supply a standard error or interval.")
        if mode == "sobol_scrambled" and row.get("digital_shift_seed") != str(run_seed):
            raise SystemExit("The requested Sobol shift seed was not applied.")
    return row


mc = simulate("none", pairs, seed)
fixed = simulate("sobol", pairs, seed)
prices = [simulate("sobol_scrambled", pairs // shifts, seed + i)["price"] for i in range(shifts)]
shift_se = stdev(prices) / math.sqrt(shifts)

# With no rebate, the call cannot pay on any path that survives the barrier.
barrier = price("barrier", "mc", "call", "up", "out", 100, 115, 110, 0,
                0.03, 0.01, 0.2, 1, 2048, 17, 1, "none", "none", 4)
if (barrier.get("control_variate") is not False or barrier["price"] != 0
        or barrier.get("std_error") != 0):
    raise SystemExit("Expected a zero payoff with the barrier stock control off.")

print(f"""European call
Spot 100, strike 105, nine months to expiry. The annual rate is 3%,
the dividend yield is 1% and volatility is 25%.
Black-Scholes price (rounded by quant_cli)    {reference['price']}

Method                         Price      Estimated standard error
Monte Carlo (counter RNG)   {mc['price']:>9.6f}      {mc['std_error']:.6f}
One fixed Sobol net         {fixed['price']:>9.6f}      unavailable
Mean of {shifts} shifted nets      {mean(prices):>9.6f}      {shift_se:.6f}

Each method uses a total of {pairs:,} antithetic pairs ({2 * pairs:,} paths)
and a stock control variate. Monte Carlo (seed {seed}) averages the adjusted
payoffs for opposite shocks. Each pair counts as one observation when
estimating the standard error.

Points in a Sobol net are dependent. With sobol, changing the seed
repeats the same net. With sobol_scrambled, seeds {seed} through {seed + shifts - 1}
give {shifts} digitally shifted nets of {pairs // shifts:,} pairs each. Their prices are
the observations. Divide the sample standard deviation of those prices
by the square root of {shifts} to estimate the standard error of their mean.

An exact check on an up-and-out call
Any path that finishes above the strike of 115 must cross the barrier
at 110. With no rebate, every payoff is zero. The engine disables the
stock control because the adjustment would bias the price if applied
only to paths that survive.
Price {barrier['price']}    Standard error {barrier['std_error']}""")
PY
