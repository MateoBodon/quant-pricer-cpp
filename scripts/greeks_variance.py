#!/usr/bin/env python3
"""Compare the sampling errors of two gamma estimators using the same pairs."""
import argparse
import csv
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pyquant_pricer as qp


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--artifacts",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "docs/artifacts",
    )
    ap.add_argument("--seed", type=int, default=424242)
    args = ap.parse_args()
    args.artifacts.mkdir(parents=True, exist_ok=True)

    contract = qp.McParams()
    contract.spot = contract.strike = 100
    contract.rate = 0.03
    contract.dividend = 0.01
    contract.vol = 0.2
    contract.time = 1
    contract.seed = args.seed
    contract.antithetic = True
    contract.control_variate = False
    rows = []
    for pairs in (100000, 200000, 400000, 800000):
        contract.num_paths = pairs
        result = qp.mc_greeks_call(contract)
        errors = result.gamma_lrm.std_error, result.gamma_mixed.std_error
        if not all(math.isfinite(se) and se > 0 for se in errors):
            raise ValueError(f"Invalid standard error at {pairs} pairs")
        rows.append((pairs, *errors))

    with (args.artifacts / "greeks_variance.csv").open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(("pairs", "gamma_lrm_se", "gamma_mixed_se"))
        writer.writerows(rows)

    counts, lr, mixed = zip(*rows)
    fig, ax = plt.subplots(figsize=(7.2, 4.2), layout="constrained")
    ax.plot(counts, lr, "o-", color="#1462a5", label="Likelihood ratio")
    ax.plot(counts, mixed, "s--", color="#007163", label="Mixed estimator")
    ax.set_title(
        "Sampling error of call gamma",
        loc="left",
        weight="bold",
        color="#162e43",
        pad=10,
    )
    ax.set_xlabel("Antithetic pairs")
    ax.set_ylabel("Standard error")
    ax.set_xticks(counts, [f"{n:,}" for n in counts])
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter("{x:.5f}")
    ax.grid(axis="y", color="#dae2e8")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    fig.savefig(args.artifacts / "greeks_variance.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
