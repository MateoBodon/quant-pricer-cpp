"""Native benchmark v2. Measure pairs per second and precision across runs."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

import pandas as pd

PROTOCOL = "mc-pairs-v2"
STEPS = {"European": 1, "Asian": 64, "Barrier": 32}
METHODS = ("PRNG", "Sobol")
PAIR_FIELDS = ("threads", "pairs", "pairs_per_sec", "real_time_ms")
PRICE_FIELDS = (
    "payoff",
    "method",
    "steps",
    "runs",
    "pairs_per_run",
    "price",
    "std_error",
    "real_time_ms",
)
SOURCE = "mc_json_sha256"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def positive(row: dict, key: str) -> float:
    value = row.get(key)
    if (
        isinstance(value, bool)
        or not isinstance(value, (float, int))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(
            f"Expected a positive finite {key} in {row.get('name', 'benchmark row')}"
        )
    return value


def milliseconds(row: dict) -> float:
    if (
        row.get("error_occurred")
        or row.get("skipped")
        or row.get("run_type") != "iteration"
        or row.get("repetitions") != 1
    ):
        raise ValueError(
            "Collect one successful timing per case, without benchmark aggregates"
        )
    unit = row.get("time_unit")
    if unit not in {"ns", "us", "ms", "s"}:
        raise ValueError(f"Unknown timing unit {unit}")
    return (
        positive(row, "real_time") * {"ns": 1e-6, "us": 1e-3, "ms": 1, "s": 1e3}[unit]
    )


def validate(pairs: pd.DataFrame, prices: pd.DataFrame) -> None:
    """Reject partial runs and inconsistent counters, including after CSV export."""
    if pairs.empty or prices.empty:
        raise ValueError("Both throughput and replicated prices are required")
    counts = set()
    for row in pairs.to_dict("records"):
        for key in PAIR_FIELDS:
            positive(row, key)
        n = row["threads"]
        if n not in (1, 2, 4, 8) or n in counts:
            raise ValueError(
                "Thread counts must be unique and selected from 1, 2, 4 and 8"
            )
        counts.add(n)
        if row["pairs"] != 1_000_000 or not math.isclose(
            row["pairs_per_sec"] * row["real_time_ms"] / 1000,
            row["pairs"],
            rel_tol=1e-6,
        ):
            raise ValueError("Throughput disagrees with elapsed time or the pair count")
    if 1 not in counts:
        raise ValueError("Missing single-thread measurement")
    seen = set()
    for row in prices.to_dict("records"):
        for key in PRICE_FIELDS[2:]:
            positive(row, key)
        pair = row.get("payoff"), row.get("method")
        if pair in seen or pair[0] not in STEPS or pair[1] not in METHODS:
            raise ValueError(f"Unexpected or repeated payoff and method {pair}")
        seen.add(pair)
        if (
            row["steps"] != STEPS[pair[0]]
            or row["runs"] != 16
            or row["pairs_per_run"] != 4096
        ):
            raise ValueError(f"Wrong grid or sample size for {pair}")
    if len(seen) != len(STEPS) * len(METHODS):
        raise ValueError(
            "Each payoff requires a pseudorandom and a shifted Sobol estimate"
        )


def parse_mc(benches: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    rates, prices = [], []
    for row in benches:
        parts = row["name"].split("/")
        if len(parts) != 4 or parts[0] != "MC" or parts[-1] != "real_time":
            raise ValueError(
                f"Rebuild bench_mc for {PROTOCOL}. Unexpected case {row['name']}"
            )
        _, kind, variant, _ = parts
        elapsed = milliseconds(row)
        if kind == "Pairs":
            rates.append(
                (
                    int(variant),
                    positive(row, "pairs"),
                    positive(row, "pairs/s"),
                    elapsed,
                )
            )
        else:
            prices.append(
                (
                    kind,
                    variant,
                    *(positive(row, key) for key in PRICE_FIELDS[2:-1]),
                    elapsed,
                )
            )
    pairs = pd.DataFrame(rates, columns=PAIR_FIELDS).sort_values("threads")
    cases = pd.DataFrame(prices, columns=PRICE_FIELDS)
    validate(pairs, cases)
    return pairs, cases


def read_tables(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    pairs = pd.read_csv(folder / "bench_mc_pairs.csv")
    prices = pd.read_csv(folder / "bench_mc_replicates.csv")
    validate(pairs, prices)
    sources = set(pairs[SOURCE]) | set(prices[SOURCE])
    raw = folder / "bench_mc.json"
    if len(sources) != 1 or not all(
        isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s)
        for s in sources
    ):
        raise ValueError(
            "The two benchmark tables must come from the same recorded run"
        )
    if raw.exists() and digest(raw) not in sources:
        raise ValueError("The benchmark tables do not match the recorded run")
    return pairs.sort_values("threads"), prices
