#!/usr/bin/env python3
"""Calibrate Quant Pricer's coverage tests for short, one-session histories.

Use --observations-csv for the scored rows from report.py. The CSV has no
confidence field. Supply the same --alpha that produced the forecasts.
Use --trials to check the size of the 5% frequency test before seeing data.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext
from fractions import Fraction
from itertools import groupby
from math import comb
from pathlib import Path

# The reference implementation stores exact integer powers and probabilities.
# Bound their size even when a file is accidentally supplied at tick frequency.
MAX_TRIALS = 2048

# exp(z**2 / 2), where the standard normal CDF at z equals 0.975.
# Compare ratios directly. Subtracting logs of large integers can flip the
# decision for zero breaches near the 5% boundary.
CHI_SQUARE_CUTOFF = Fraction("6.82593556192590308498193854281277917591442713105654")


@dataclass(frozen=True)
class Tail:
    statistic: float
    chi_square: float
    exact: Fraction


@dataclass(frozen=True)
class Coverage:
    observations: int
    breaches: int
    transitions: tuple[int, int, int, int]  # 00, 01, 10, 11
    frequency: Tail
    independence: Tail
    combined: Tail


def _confidence(alpha: str) -> Fraction:
    # Subtracting a binary float from 1 can break ties between breach counts.
    if not isinstance(alpha, str) or not re.fullmatch(r"0?\.[0-9]{1,16}", alpha):
        raise ValueError("Give confidence as decimal text, e.g. 0.99 (up to 16 places)")
    value = Fraction(alpha)
    if not 0 < value < 1:
        raise ValueError("Confidence must be strictly between zero and one")
    return value


def _check_length(n: int) -> None:
    if type(n) is not int or not 2 <= n <= MAX_TRIALS:
        raise ValueError(f"Supply 2 to {MAX_TRIALS} ordered forecasts")


def _log_ratio(score: Fraction) -> float:
    """Return half the LR statistic, keeping small departures from 1."""
    if score < 2:
        return math.log1p(float(score - 1))
    shift = max(0, score.numerator.bit_length() - score.denominator.bit_length() - 1)
    return math.log(float(score / (1 << shift))) + shift * math.log(2)


def _tail(score: Fraction, df: int, probability: Fraction) -> Tail:
    half = _log_ratio(score)
    large_sample = math.erfc(math.sqrt(half)) if df == 1 else math.exp(-half)
    return Tail(2 * half, large_sample, probability)


class _Law:
    """Exact score exp(LR/2) and null weights for n independent outcomes."""

    def __init__(self, n: int, alpha: str):
        _check_length(n)
        confidence = _confidence(alpha)
        self.n = n
        self.within = confidence.numerator
        self.hit = confidence.denominator - self.within
        self.center = n * self.hit // confidence.denominator
        self.total = confidence.denominator**n
        # Empty cells in a fitted likelihood contribute 0**0 = 1.
        self.power = [j**j for j in range(n + 1)]

    def count_score(self, k: int) -> tuple[Fraction, int]:
        """Frequency score, and integer weight of one ordering with k hits."""
        p, n = self.power, self.n
        weight = self.hit**k * self.within ** (n - k)
        fitted = p[k] * p[n - k]
        return Fraction(fitted * self.total, p[n] * weight), weight

    def transition_score(self, cells: tuple[int, int, int, int]) -> Fraction:
        """Separate fitted rows versus one fitted rate on the n-1 successors."""
        a, b, c, d = cells
        p = self.power
        return Fraction(
            p[self.n - 1] * p[a] * p[b] * p[c] * p[d],
            p[a + b] * p[c + d] * p[a + c] * p[b + d],
        )

    def orderings(self, k: int, threshold: Fraction) -> int:
        """Count histories with k hits and transition score >= threshold."""
        if threshold <= 1:
            return comb(self.n, k)
        if k == 0 or k == self.n:
            return 0

        # Reversal preserves the score. Combine the two ways the ends differ.
        zeros = self.n - k
        answer = 0
        for first, last, copies in ((0, 0, 1), (0, 1, 2), (1, 1, 1)):
            ends = first + last
            # r runs of ones alternate with r + 1 - first - last runs of zeros.
            lo, hi = max(1, ends), min(k, zeros - 1 + ends)
            if lo > hi:
                continue
            p = self.power
            # Count the first n-1 observations by row and the last n-1 by
            # column. A final hit removes a hit from the row totals.
            rows = p[k - last] * p[zeros - (1 - last)]
            columns = p[k - first] * p[zeros - (1 - first)]
            margins = rows * columns
            cutoff = threshold.numerator * margins
            scale = threshold.denominator * p[self.n - 1]

            def include(r: int) -> bool:
                cells = p[zeros - r - 1 + ends] * p[r - first] * p[r - last] * p[k - r]
                return cells * scale >= cutoff

            # With fixed margins, log(score) is convex in r. Split at the
            # continuous minimum, where n11 equals its fitted pooled value.
            middle = (k * (self.n - 1) - (k - first) * (k - last)) // (self.n - 1)
            split = max(lo, min(middle + 1, hi + 1))
            left, right = lo, split
            while left < right:
                mid = (left + right) // 2
                if include(mid):
                    left = mid + 1
                else:
                    right = mid
            stop = left
            left, right = split, hi + 1
            while left < right:
                mid = (left + right) // 2
                if include(mid):
                    right = mid
                else:
                    left = mid + 1
            start = left

            # Empty middle interval means every placement qualifies.
            if stop == start:
                count = comb(self.n - 2, k - ends)
            else:
                count = _run_count(k, zeros, ends, lo, stop)
                count += _run_count(k, zeros, ends, start, hi + 1)
            answer += copies * count
        return answer


def _run_count(ones: int, zeros: int, ends: int, lo: int, stop: int) -> int:
    """Sum C(ones-1, r-1) C(zeros-1, r-ends) over lo <= r < stop."""
    if lo >= stop:
        return 0
    paths = comb(ones - 1, lo - 1) * comb(zeros - 1, lo - ends)
    total = paths
    for r in range(lo, stop - 1):
        paths = paths * (ones - r) * (zeros - 1 - r + ends) // (r * (r + 1 - ends))
        total += paths
    return total


def exact_coverage(exceptions, alpha: str) -> Coverage:
    """Use ordered integer 0/1 indicators and decimal confidence, e.g. '0.99'."""
    n = len(exceptions)
    law = _Law(n, alpha)
    if any(type(x) is not int or x not in (0, 1) for x in exceptions):
        raise ValueError("Each indicator must be the integer zero or one")
    k = sum(exceptions)
    cells = [0] * 4
    for previous, current in zip(exceptions, exceptions[1:]):
        cells[2 * previous + current] += 1
    table = tuple(cells)
    frequency, _ = law.count_score(k)
    independence = law.transition_score(table)
    combined = frequency * independence
    # For independence only, condition on k. Each arrangement is equally likely.
    count = law.orderings(k, independence)
    # Start from all the mass and subtract only strictly smaller scores.
    # The frequency score increases outwards from the expected count.
    # Beyond the combined threshold every arrangement passes both cutoffs,
    # since the transition multiplier is at least one.
    freq_mass = combined_mass = law.total
    for side in (range(law.center, -1, -1), range(law.center + 1, n + 1)):
        for hits in side:
            score, weight = law.count_score(hits)
            if score >= combined:
                break
            possible = comb(n, hits)
            if score < frequency:
                freq_mass -= possible * weight
            # The sum in risk.cpp includes day one in the frequency test,
            # so both initial states enter the reference distribution.
            included = law.orderings(hits, combined / score)
            combined_mass -= (possible - included) * weight
    return Coverage(
        n,
        k,
        table,
        _tail(frequency, 1, Fraction(freq_mass, law.total)),
        _tail(independence, 1, Fraction(count, comb(n, k))),
        _tail(combined, 2, Fraction(combined_mass, law.total)),
    )


def frequency_size(n: int, alpha: str):
    """Rejection probabilities at 5% under the specified independent null."""
    law = _Law(n, alpha)
    outcomes = []
    for k in range(n + 1):
        ratio, weight = law.count_score(k)
        outcomes.append((ratio, k, comb(n, k) * weight))
    ranked = sorted(outcomes, reverse=True)
    approximate, exact = [], []
    tail_mass = approx_size = exact_size = 0
    for score, tied in groupby(ranked, key=lambda row: row[0]):
        group = list(tied)
        mass = sum(row[2] for row in group)
        tail_mass += mass
        if score >= CHI_SQUARE_CUTOFF:
            approximate.extend(row[1] for row in group)
            approx_size += mass
        if 20 * tail_mass <= law.total:
            exact.extend(row[1] for row in group)
            exact_size += mass
    return (
        (sorted(approximate), Fraction(approx_size, law.total)),
        (sorted(exact), Fraction(exact_size, law.total)),
    )


def _number(text: str) -> Decimal:
    if not re.fullmatch(
        r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", text
    ):
        raise ValueError("Expected finite decimal returns, losses and thresholds")
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("Invalid decimal value") from exc


def _observations(path: Path, by_year: bool):
    """Read the scored rows once. The estimation window is already excluded."""
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f, strict=True)
        header = next(rows, [])
        required = {"session", "ret", "loss", "var", "breach"}
        if by_year:
            required.add("date")
        if not required.issubset(header):
            raise ValueError("Required columns are " + ", ".join(sorted(required)))
        if len(set(header)) != len(header) or any(
            not key or key.strip() != key for key in header
        ):
            raise ValueError("Use distinct, nonempty column names without padding")
        previous = day = None
        result = []
        for row in rows:
            if len(result) == MAX_TRIALS:
                raise ValueError(f"More than {MAX_TRIALS} forecasts")
            if len(row) != len(header):
                raise ValueError(f"Wrong number of fields at line {rows.line_num}")
            data = dict(zip(header, row))
            try:
                if not re.fullmatch(r"[0-9]+", data["session"]):
                    raise ValueError("Expected a nonnegative session number")
                session = int(data["session"])
                if previous is not None and session != previous + 1:
                    raise ValueError("Sessions must be consecutive and increasing")
                previous = session
                if "date" in data:
                    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", data["date"]):
                        raise ValueError("Expected a date in YYYY-MM-DD format")
                    stamp = date.fromisoformat(data["date"])
                    if day is not None and stamp <= day:
                        raise ValueError("Dates must be strictly increasing")
                    day = stamp
                loss = _number(data["loss"])
                if loss != _number(data["ret"]).copy_negate():
                    raise ValueError("Loss must be the negative of the return")
                hit = int(loss > _number(data["var"]))
                if data["breach"] != str(hit):
                    raise ValueError("Breach must be 1 if loss > var and 0 otherwise")
                result.append((day, hit))
            except ValueError as exc:
                raise ValueError(f"Line {rows.line_num}. {exc}") from exc
    _check_length(len(result))
    return result


def _assumption(confidence: Fraction) -> str:
    # The confidence input has at most 16 decimal places. Preserve them all.
    with localcontext() as ctx:
        ctx.prec = 20
        rate = (1 - confidence) * 100
        pct = Decimal(rate.numerator) / rate.denominator
        return f"Assumed breach rate: {pct:f}%"


def _format(value: Fraction, *, percent=False) -> str:
    # A float rounds some small, positive probabilities to zero.
    with localcontext() as ctx:
        ctx.prec = 12
        scaled = Decimal(value.numerator) * (100 if percent else 1) / value.denominator
        result = format(scaled, ".8g")
        if 0 < scaled < Decimal("0.0001"):
            result = format(scaled, ".7e")
        return result + ("%" if percent else "")


def _ranges(counts: list[int]) -> str:
    parts = []
    for _, group in groupby(enumerate(counts), key=lambda pair: pair[1] - pair[0]):
        hits = [count for _, count in group]
        parts.append(str(hits[0]) if len(hits) == 1 else f"{hits[0]} to {hits[-1]}")
    return " or ".join(parts) or "none"


def _size_report(n: int, alpha: str) -> str:
    approx, exact = frequency_size(n, alpha)
    confidence = _confidence(alpha)
    lines = [
        f"Frequency test at 5% for {n} independent forecasts",
        _assumption(confidence),
        f"Chance of no breaches: {_format(confidence**n, percent=True)}",
        "",
        f"{'Rule':<13} {'Rejection rate':>16}   Breach counts that reject",
    ]
    for rule, (counts, size) in (("Chi-square", approx), ("Exact", exact)):
        lines.append(
            f"{rule:<13} {_format(size, percent=True):>16}   {_ranges(counts)}"
        )
    return "\n".join(lines)


def _period(label: str, rows, alpha: str) -> str:
    flags = [hit for _, hit in rows]
    n = len(flags)
    heading = f"{label}   Forecasts: {n}   Breaches: {sum(flags)}"
    if n == 1:
        return heading + "\nAt least two forecasts are needed to compare transitions."
    result = exact_coverage(flags, alpha)
    lines = [
        heading,
        "Transitions: "
        + ", ".join(f"{i:02b} = {count}" for i, count in enumerate(result.transitions)),
        f"{'Test':<16} {'LR':>13} {'Chi-square p':>16} {'Exact p':>16}",
    ]
    for name in ("frequency", "independence", "combined"):
        tail = getattr(result, name)
        limit = f"{tail.chi_square:.8g}" if tail.chi_square else "underflow"
        lines.append(
            f"{name.title():<16} {tail.statistic:13.8g} "
            f"{limit:>16} {_format(tail.exact):>16}"
        )
    return "\n".join(lines)


def _file_report(path: Path, alpha: str, by_year: bool) -> str:
    confidence = _confidence(alpha)
    rows = _observations(path, by_year)
    first, last = rows[0][0], rows[-1][0]
    label = f"{first} to {last}" if first else "Full history"
    lines = [
        _assumption(confidence),
        "Exact p-values include ties. Independence conditions on the breach count.",
        "",
        _period(label, rows, alpha),
    ]
    if by_year:
        for year, group in groupby(rows, key=lambda row: row[0].year):
            lines.extend(["", _period(str(year), list(group), alpha)])
    return "\n".join(lines)


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f"Supply {option_string} only once")
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--alpha",
        required=True,
        action=_Once,
        help="VaR confidence as a decimal, e.g. 0.99",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--trials", type=int, action=_Once, help="Number of independent forecasts"
    )
    source.add_argument(
        "--observations-csv", type=Path, action=_Once, help="Scored rows from report.py"
    )
    parser.add_argument(
        "--by-year", action="store_true", help="Also show each year in a dated CSV"
    )
    args = parser.parse_args(argv)
    try:
        if args.trials is not None:
            if args.by_year:
                parser.error("--by-year needs --observations-csv with dates")
            report = _size_report(args.trials, args.alpha)
        else:
            report = _file_report(args.observations_csv, args.alpha, args.by_year)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
    print(report)


if __name__ == "__main__":
    main()
