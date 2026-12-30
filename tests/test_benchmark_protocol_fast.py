"""Exercise native benchmark parsing and reject incomplete or mixed releases."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import benchmark_protocol as protocol
import generate_bench_artifacts as figures
import generate_metrics_summary as summary


def row(name, **fields):
    return dict(
        name=name,
        run_type="iteration",
        repetitions=1,
        real_time=10,
        time_unit="ms",
        **fields,
    )


def sample():
    # Schema fixtures, independent of any measured performance.
    rates = [row("MC/Pairs/1/real_time", pairs=1_000_000, **{"pairs/s": 1e8})]
    prices = [
        row(
            f"MC/{kind}/{method}/real_time",
            price=1,
            std_error=0.1,
            steps=steps,
            runs=16,
            pairs_per_run=4096,
        )
        for kind, steps in protocol.STEPS.items()
        for method in protocol.METHODS
    ]
    return rates + prices


class BenchmarkProtocol(unittest.TestCase):
    def test_units_and_disallowed_output(self):
        cases = sample()
        cases[0].update(real_time=10_000, time_unit="us")
        cases[1].update(real_time=4_000_000, time_unit="ns")
        rates, results = protocol.parse_mc(cases)
        self.assertEqual(rates.iloc[0].real_time_ms, 10)
        self.assertEqual(results.iloc[0].real_time_ms, 4)
        for patch in (
            {"std_error": float("nan")},
            {"std_error": None},
            {"price": 0},
            {"time_unit": "cycles"},
            {"runs": 1},
            {"pairs_per_run": 8192},
            {"steps": 1},
            {"repetitions": 3},
            {"error_occurred": True},
        ):
            invalid = sample()
            invalid[-1].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                protocol.parse_mc(invalid)
        for invalid in (
            cases[:-1],
            cases[1:],
            cases + cases[:1],
            cases + cases[-1:],
            [row("BM_MC_PathsPerSecond/1")] + cases[1:],
        ):
            with self.assertRaises(ValueError):
                protocol.parse_mc(invalid)
        cases[0]["pairs/s"] *= 2
        with self.assertRaises(ValueError):
            protocol.parse_mc(cases)

    def test_serial_run_preserves_an_earlier_scaling_plot(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            a, b = d / "mc.json", d / "pde.json"
            a.write_text(json.dumps({"benchmarks": sample()}))
            b.write_text('{"benchmarks":[]}')
            out = d / "bench"
            out.mkdir()
            old = out / "bench_mc_pairs.png"
            old.write_bytes(b"prior scaling result")
            with patch.object(
                figures, "parse_pde", return_value=(None, None, None)
            ), self.assertRaisesRegex(FileExistsError, "fresh"):
                figures._report(out, a, b)
            self.assertEqual(list(out.iterdir()), [old])
            self.assertEqual(old.read_bytes(), b"prior scaling result")

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "Bash driver")
    def test_retained_benchmarks_stop_the_driver_before_the_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = (
                Path(__file__).resolve().parents[1] / "scripts" / "reproduce_all.sh"
            )
            command = root / "scripts" / source.name
            command.parent.mkdir()
            shutil.copyfile(source, command)
            bench = root / "docs" / "artifacts" / "bench"
            bench.mkdir(parents=True)
            prior = bench / "bench_mc.json"
            prior.write_bytes(b"first run")
            result = subprocess.run(
                ["bash", str(command)],
                env=dict(os.environ, CLEAN_ARTIFACTS="0"),
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("fresh checkout", result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertEqual(prior.read_bytes(), b"first run")
            self.assertEqual(list(bench.parent.iterdir()), [bench])

    def test_archive_and_incomplete_new_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "bench"
            folder.mkdir()
            (folder / "bench_mc_paths.csv").write_text("threads,paths_per_sec\n1,1\n")
            (folder / "bench_mc_equal_time.csv").write_text(
                "payoff,method,time_scaled_error\ncall,PRNG,1\n"
            )
            self.assertEqual(summary.benchmark_metrics(root)["protocol"], "legacy")
            raw = folder / "bench_mc.json"
            raw.write_text(json.dumps({"benchmarks": sample()}))
            self.assertEqual(summary.benchmark_metrics(root)["status"], "parse_error")
            rates, prices = protocol.parse_mc(figures.load_benchmarks(raw))
            for frame in rates, prices:
                frame[protocol.SOURCE] = protocol.digest(raw)
            rates.to_csv(folder / "bench_mc_pairs.csv", index=False)
            self.assertEqual(summary.benchmark_metrics(root)["status"], "parse_error")
            prices.to_csv(folder / "bench_mc_replicates.csv", index=False)
            report = summary.benchmark_metrics(root)
            self.assertEqual(report["protocol"], protocol.PROTOCOL)
            self.assertEqual(len(report["replicates"]), 6)
            self.assertNotIn("mc_paths", report)
            raw.write_text(raw.read_text() + "\n")
            self.assertEqual(summary.benchmark_metrics(root)["status"], "parse_error")
            raw.write_text('{"benchmarks":[{"iterations":1,"iterations":4}]}')
            with self.assertRaises(ValueError):
                figures.load_benchmarks(raw)


if __name__ == "__main__":
    unittest.main()
