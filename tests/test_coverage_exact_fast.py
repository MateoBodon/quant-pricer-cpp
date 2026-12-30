#!/usr/bin/env python3
"""Compare the exact tails with all ordered paths through eight observations."""

from __future__ import annotations

import io
import math
import sys
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import coverage_exact as coverage  # noqa: E402


def fitted(events):
    """Likelihood at the sample proportion, multiplying one event at a time."""
    if not events:
        return F(1)
    mean = F(sum(events), len(events))
    return math.prod(mean if hit else 1 - mean for hit in events)


def reference(n, alpha):
    """Brute force. No run counts, log likelihoods or search for tail cutoffs."""
    paths = []
    freq, pairs, both = Counter(), {}, Counter()
    confidence = F(alpha)
    for seq in product((0, 1), repeat=n):
        weight = math.prod(1 - confidence if hit else confidence for hit in seq)
        rows = [[], []]
        for old, new in zip(seq, seq[1:]):
            rows[old].append(new)
        u = fitted(seq) / weight
        i = fitted(rows[0]) * fitted(rows[1]) / fitted(seq[1:])
        paths.append((seq, u, i))
        freq[u] += weight
        pairs.setdefault(sum(seq), Counter())[i] += 1
        both[u * i] += weight
    assert sum(freq.values()) == sum(both.values()) == 1

    def tail(histogram, threshold):
        return sum(mass for score, mass in histogram.items() if score >= threshold)

    for seq, u, i in paths:
        orders = pairs[sum(seq)]
        yield (
            seq,
            tail(freq, u),
            F(tail(orders, i), sum(orders.values())),
            tail(both, u * i),
        )


class Probabilities(unittest.TestCase):
    def test_all_paths(self):
        for alpha in ("0.99", "0.8", "0.5", "0.12"):
            for n in range(2, 9):
                rejects = Counter()
                for seq, freq, pairs, both in reference(n, alpha):
                    ans = coverage.exact_coverage(seq, alpha)
                    self.assertEqual(
                        (
                            ans.frequency.exact,
                            ans.independence.exact,
                            ans.combined.exact,
                        ),
                        (freq, pairs, both),
                        (alpha, seq),
                    )
                    if freq <= F(1, 20):
                        k = sum(seq)
                        rejects[k] += F(alpha) ** (n - k) * (1 - F(alpha)) ** k
                _, exact = coverage.frequency_size(n, alpha)
                self.assertEqual(exact, (sorted(rejects), sum(rejects.values())))

    def test_combined_ties_across_counts(self):
        for flags in ([0, 1, 0], [0, 1, 1], [1, 1, 0]):
            result = coverage.exact_coverage(flags, "0.8")
            self.assertEqual(result.combined.exact, F(29, 125))
        # A different specified probability really can split a tie.
        result = coverage.exact_coverage([0, 1, 1], ".8000000000000001")
        self.assertAlmostEqual(float(result.combined.exact), 0.104)

    def test_no_breaches(self):
        approximate, exact = coverage.frequency_size(250, "0.99")
        self.assertEqual(approximate[0], [0, *range(7, 251)])
        self.assertEqual(exact[0], list(range(7, 251)))
        self.assertEqual(approximate[1] - exact[1], F(99, 100) ** 250)
        self.assertAlmostEqual(float(approximate[1]), 0.094759964)
        result = coverage.exact_coverage([0] * 250, "0.99")
        self.assertEqual(result.frequency.exact, approximate[1])
        self.assertEqual(result.independence.exact, 1)
        self.assertLess(result.frequency.chi_square, 0.05)

    def test_near_the_chi_square_boundary(self):
        # For zero hits the LR is -500 * log(confidence).
        for alpha, reject in (
            (".9923465205317571", True),
            (".9923465205317574", False),
        ):
            approx, _ = coverage.frequency_size(250, alpha)
            self.assertEqual(0 in approx[0], reject)
            result = coverage.exact_coverage([0] * 250, alpha)
            self.assertEqual(result.frequency.chi_square <= 0.05, reject)

    def test_invalid_inputs(self):
        for flags in ([], [0], [0, True], [1, 0.0], [-1, 0], [1, 2], [1] * 2049):
            with self.assertRaises(ValueError):
                coverage.exact_coverage(flags, "0.99")
        for alpha in ("0", "1.0", "nan", 0.99, ".0", ".10000000000000001"):
            with self.assertRaises(ValueError):
                coverage.exact_coverage([1, 0], alpha)


HEADER = "session,date,ret,loss,var,breach\n"
FIRST = "250,2022-12-30,-0.01,0.01,0.01,0\n"
SECOND = "251,2023-01-03,-0.02,0.02,0.01999999999999999999,1\n"
LAST = "252,2023-01-04,0.02,-0.02,0.018,0\n"


def run(*args):
    buf = io.StringIO()
    with redirect_stdout(buf), redirect_stderr(buf):
        try:
            coverage.main(args)
        except SystemExit as exc:
            if exc.code == 2:
                return False, buf.getvalue()
            raise
    return True, buf.getvalue()


class Input(unittest.TestCase):
    def test_csv(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.csv"

            def report(text, *args):
                path.write_text(text, encoding="utf-8-sig")
                return run("--alpha", "0.8", "--observations-csv", str(path), *args)

            valid = HEADER + FIRST + SECOND + LAST
            ok, output = report(valid, "--by-year")
            self.assertTrue(ok, output)
            self.assertIn("Assumed breach rate: 20%", output)
            self.assertIn("Forecasts: 3   Breaches: 1", output)
            self.assertIn("01 = 1, 10 = 1", output)
            self.assertIn("2022   Forecasts: 1", output)
            self.assertIn("2023   Forecasts: 2", output)
            self.assertIn("0.232", output)
            undated = "session,ret,loss,var,breach\n0,1,-1,0,0\n1,-1,1,0,1\n"
            self.assertTrue(report(undated)[0])
            self.assertFalse(report(undated, "--by-year")[0])
            for bad in (
                HEADER + FIRST,
                valid.replace("var", "loss"),
                valid.replace("breach", "flag"),
                valid.replace("252", "253"),
                valid.replace("2023-01-04", "2023-01-03"),
                valid.replace("2023-01-03", "2023-02-30"),
                valid.replace("0.018", "nan"),
                valid.replace("-0.02,", "-0.01,"),
                valid.replace("0.01,0\n", "0.01,1\n"),
                valid.replace("0.018,0", "0.018,"),
                valid + "\n",
                valid + '"unfinished',
                valid + "253,2023-01-05,0,0,1,0,0\n",
            ):
                ok, error = report(bad)
                self.assertFalse(ok, bad)
                self.assertNotIn("Forecasts:", error)
            self.assertFalse(report(valid, "--observations-csv", str(path))[0])

    def test_options(self):
        ok, text = run("--trials", "250", "--alpha", "0.99")
        self.assertTrue(ok, text)
        self.assertIn("0 or 7 to 250", text)
        self.assertIn("1.3701448%", text)
        self.assertFalse(run("--trials", "250")[0])
        for extra in (["--alpha", ".95"], ["--by-year"], ["--trials", "10"]):
            self.assertFalse(run("--alpha", ".99", "--trials", "20", *extra)[0])


if __name__ == "__main__":
    unittest.main()
