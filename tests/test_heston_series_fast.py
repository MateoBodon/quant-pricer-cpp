#!/usr/bin/env python3
"""Heston series checks on the repository's mathematical input."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import manifest_utils
import report_files


class HestonSeries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.first = self.root / "fit_20240614.csv"
        self.second = self.root / "earlier_name.csv"
        self.manifest = self.root / "manifest.json"
        sample = ROOT / "data" / "samples" / "spx_20240614_sample.csv"
        self.first.write_bytes(sample.read_bytes())
        self.second.write_text(sample.read_text().replace("2024-06-14", "2024-06-17"))

    def test_plot_command_aligns_dates_inputs_and_estimates(self):
        # Two identical surfaces with different date labels and reversed input
        # order. An index-dependent restart used to give them different fits.
        folder = self.root / "out"
        table = folder / "series.csv"
        figure = folder / "series.png"
        cmd = [
            sys.executable,
            str(ROOT / "scripts" / "heston_series_plot.py"),
            "--inputs",
            str(self.second),
            str(self.first),
            "--metric",
            "price",
            "--fast",
            "--seed",
            "23",
            "--retries",
            "2",
            "--output-csv",
            str(table),
            "--output-png",
            str(figure),
        ]
        subprocess.check_call(
            cmd, cwd=ROOT, env=dict(os.environ, QUANT_MANIFEST_PATH=str(self.manifest))
        )
        self.assertTrue(figure.read_bytes().startswith(b"\x89PNG"))
        with table.open(newline="") as f:
            rows = list(csv.DictReader(f))
        run = json.loads(self.manifest.read_text())["runs"]["heston_params_series"]
        dates = ["2024-06-14", "2024-06-17"]
        self.assertEqual([r["date"] for r in rows], dates)
        self.assertEqual(run["dates"], dates)
        self.assertEqual([r["date"] for r in run["rows"]], dates)
        for i, path in enumerate((self.first, self.second)):
            row = rows[i]
            self.assertEqual(Path(run["inputs"][i]).name, path.name)
            self.assertEqual(Path(row["input_csv"]).name, path.name)
            self.assertEqual(
                run["input_descriptors"][i]["sha256"],
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
            params = json.loads(Path(row["params_json"]).read_text())
            self.assertEqual(params["settings"]["seed"], 23)
            self.assertEqual(params["figure"], row["figure_png"])
            self.assertEqual(params["table"], row["table_csv"])
            for key in ("figure_png", "table_csv"):
                self.assertTrue(Path(row[key]).is_file())
        for key in (
            "kappa",
            "theta",
            "sigma_v",
            "rho",
            "v0",
            "rmse_price",
            "rmse_vol",
            "rmspe_vol_pct",
        ):
            self.assertEqual(rows[0][key], rows[1][key], key)

    def test_preflight_rejects_overlaps_before_calibrating(self):
        import calibrate_heston as single
        import calibrate_heston_series as series
        import heston_series_plot as plot

        self.manifest.write_text('{"runs": {}}\n')
        prior = {p: p.read_bytes() for p in self.root.iterdir()}
        duplicate = self.root / "dest" / "fit_20240614.csv"
        figure = self.root / "report.png"
        cases = [
            (single, ["--input", self.first, "--output-dir", self.root]),
            (
                series,
                [
                    "--inputs",
                    self.first,
                    "--output",
                    self.first,
                    "--artifacts-dir",
                    duplicate.parent,
                ],
            ),
            (
                series,
                [
                    "--inputs",
                    self.first,
                    "--output",
                    duplicate,
                    "--artifacts-dir",
                    duplicate.parent,
                ],
            ),
            (
                plot,
                [
                    "--inputs",
                    self.first,
                    "--output-csv",
                    self.first,
                    "--output-png",
                    figure,
                ],
            ),
            (
                plot,
                [
                    "--inputs",
                    self.first,
                    "--output-csv",
                    self.manifest,
                    "--output-png",
                    figure,
                ],
            ),
            (
                plot,
                [
                    "--inputs",
                    self.first,
                    "--output-csv",
                    self.root / "same.png",
                    "--output-png",
                    self.root / "same.png",
                ],
            ),
        ]
        for command, args in cases:
            with self.subTest(command=command.__name__, args=args):
                with patch.object(
                    sys, "argv", ["check", *map(str, args), "--skip-manifest"]
                ), patch.object(
                    report_files, "MANIFEST_PATH", self.manifest
                ), patch.object(
                    single, "calibrate_surface", side_effect=AssertionError
                ), patch.object(
                    series, "calibrate_surface", side_effect=AssertionError
                ):
                    with self.assertRaises(ValueError):
                        command.main()
                self.assertEqual(
                    prior, {p: p.read_bytes() for p in self.root.iterdir()}
                )

    def test_three_commands_choose_the_same_default_fit(self):
        import calibrate_heston as single
        import calibrate_heston_series as series
        import heston_series_plot as plot

        # Stop each command at the optimizer. Changing unrelated output
        # paths should never change the loss or the restart schedule.
        dest = self.root / "report"
        cases = [
            (single, ["--input", self.first, "--output-dir", dest]),
            (
                series,
                [
                    "--inputs",
                    self.first,
                    "--output",
                    dest / "table.csv",
                    "--artifacts-dir",
                    dest,
                ],
            ),
            (
                plot,
                [
                    "--inputs",
                    self.first,
                    "--output-csv",
                    dest / "plot.csv",
                    "--output-png",
                    dest / "chart.png",
                ],
            ),
        ]
        for command, args in cases:
            owner = single if command is single else series
            with self.subTest(command=command.__name__):
                with patch.object(
                    sys, "argv", ["check", *map(str, args), "--skip-manifest"]
                ), patch.object(
                    owner,
                    "calibrate_surface",
                    side_effect=RuntimeError("stop before fit"),
                ) as fit:
                    with self.assertRaisesRegex(RuntimeError, "stop before fit"):
                        command.main()
                    fit.assert_called_once()
                    self.assertEqual(fit.call_args.args[1], single.CalibrationConfig())
                self.assertEqual(list(dest.rglob("*.csv")), [])
                self.assertEqual(list(dest.rglob(".report-*")), [])

    def test_aliases_and_reserved_manifest_names(self):
        alias = self.root / "other.csv"
        os.link(self.first, alias)
        canonical = self.root / "canonical" / "manifest.json"
        for name in (alias, canonical):
            with patch.object(report_files, "ARTIFACTS_ROOT", canonical.parent):
                with self.assertRaises(ValueError):
                    with report_files.stage_report([self.first], [name]):
                        self.fail("An alias reached the writer")
        with patch.object(report_files, "MANIFEST_PATH", self.first):
            with self.assertRaises(ValueError):
                with report_files.stage_report([self.first], [], write_manifest=True):
                    self.fail("The manifest would replace an input")

    def test_relative_manifest_link_cannot_replace_another_file(self):
        target = self.root / "separate.json"
        target.write_text('{"flags":"original"}')
        try:
            self.manifest.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("This account cannot create symlinks")
        with patch.object(manifest_utils, "REPO_ROOT", self.root), patch.dict(
            os.environ, QUANT_MANIFEST_PATH=self.manifest.name
        ):
            path = manifest_utils._resolve_manifest_path()
        with patch.object(report_files, "MANIFEST_PATH", path):
            with self.assertRaisesRegex(ValueError, "symlink"):
                with report_files.stage_report([], [], write_manifest=True):
                    self.fail("The link target would be used as the manifest")
        self.assertEqual(target.read_text(), '{"flags":"original"}')

    def test_rollback_on_write_failure(self):
        old = self.root / "first.csv"
        added = self.root / "added.csv"
        last = self.root / "subdirectory" / "last.png"
        old.write_bytes(b"original table")
        last.parent.mkdir()
        last.write_bytes(b"previous chart")
        replace = os.replace

        def fail_last(path, destination):
            if destination == last:
                raise PermissionError("Chart in use")
            replace(path, destination)

        with patch.object(report_files.os, "replace", side_effect=fail_last):
            with self.assertRaisesRegex(PermissionError, "Chart in use"):
                with report_files.stage_report([self.first], [old, added, last]) as (
                    paths,
                    _,
                ):
                    for scratch in paths.values():
                        scratch.write_bytes(b"new")
        self.assertEqual(old.read_bytes(), b"original table")
        self.assertEqual(last.read_bytes(), b"previous chart")
        self.assertFalse(added.exists())
        self.assertEqual(list(self.root.rglob(".report-*")), [])

    def test_changed_surface_does_not_replace_report(self):
        out = self.root / "summary.csv"
        out.write_bytes(b"earlier report")
        with self.assertRaisesRegex(ValueError, "changed while preparing the report"):
            with report_files.stage_report([self.first], [out]) as (paths, _):
                paths[out].write_bytes(b"new summary")
                self.first.write_bytes(b"replacement surface")
        self.assertEqual(out.read_bytes(), b"earlier report")


if __name__ == "__main__":
    unittest.main()
