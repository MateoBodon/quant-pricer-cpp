#!/usr/bin/env python3
"""Check the rolling VaR thresholds, breaches and Python binding in memory."""

import csv
import datetime
import io
import math
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import matplotlib.pyplot as plt
import pyquant_pricer as qp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from report import build_var_plot, main
from risk_backtest import kupiec_pvalue
from risk_backtest import main as summarize
from risk_backtest import rolling_forecasts


def test_var_report():
    # After 250 alternating returns the mean is zero and the sample variance is 250/249.
    # The first loss of 2 breaches the 95% threshold but stays below the 99% threshold.
    for alpha, label, z, hits in (
        (0.95, "95%", 1.6448536269514722, [1, 0, 1, 0, 0]),
        (0.99, "99%", 2.3263478740408408, [0, 0, 1, 0, 0]),
        (0.99999999, "99.999999%", 5.612001243305505, [0, 0, 0, 0, 0]),
    ):
        returns = io.StringIO("ret\n" + "1\n-1\n" * 125 + "-2\n0\n-3\n0\n1\n")
        output = io.StringIO()
        axes = []

        def inspect_plot(*args, **kwargs):
            axes.append(plt.gca())

        with patch.object(plt, "savefig", inspect_plot), redirect_stdout(output):
            build_var_plot(returns, "unused.png", alpha)
        line = axes[0].lines[0]
        assert list(line.get_xdata()) == list(range(250, 255))
        assert math.isclose(line.get_ydata()[0], z * math.sqrt(250 / 249))
        assert line.get_label() == f"{label} VaR"
        assert f"{label} VaR" in output.getvalue()
        markers = axes[0].collections[0].get_offsets()
        assert list(markers[:, 0]) == [250 + i for i, hit in enumerate(hits) if hit]
        expected = qp.kupiec_christoffersen(hits, alpha)
        for name, p in (
            ("frequency", expected.p_pof),
            ("independence", expected.p_ind),
            ("combined", expected.p_cc),
        ):
            assert f"{name} p={p:.3g}" in output.getvalue()


def test_coverage_and_inputs():
    assert qp.coverage_uses_confidence_v2 is True
    assert math.isclose(
        qp.kupiec_christoffersen([0, 0], 0.99).lr_pof, -4 * math.log(0.99)
    )
    with patch.object(qp, "coverage_uses_confidence_v2", False), patch.object(
        plt, "savefig"
    ) as output:
        try:
            build_var_plot(io.StringIO("ret\n" + "0\n" * 252), "unused.png")
        except RuntimeError as e:
            assert "Rebuild pyquant_pricer" in str(e)
        else:
            raise AssertionError("Accepted the old confidence convention")
        output.assert_not_called()
    tail = qp.var_cvar_from_pnl([-10, -2] + [1] * 8, 0.9)
    assert tail.var == 2 and tail.cvar == 10
    # Independent check by integrating equal-probability bins of the empirical quantile.
    for pnl in ([-100] + [0] * 99, [-10, -2, -2, 1, 1], [2], [-8, -4, -4, -4]):
        losses = sorted(-amount for amount in pnl)
        for alpha in (0.01, 0.25, 0.5, 0.625, 0.85, 0.9, 0.99):
            cutoff = alpha * len(losses)
            weight = [max(0.0, i + 1 - max(i, cutoff)) for i in range(len(losses))]
            actual = qp.var_cvar_from_pnl(pnl, alpha)
            assert actual.var == losses[math.ceil(cutoff) - 1]
            expected = math.fsum(w * x for w, x in zip(weight, losses)) / sum(weight)
            assert math.isclose(actual.cvar, expected, rel_tol=1e-13, abs_tol=1e-13)
    for alpha in (0.95, 0.99, 0.25):
        for count in range(101):
            hits = [1] * count + [0] * (100 - count)
            expected = qp.kupiec_christoffersen(hits, alpha)
            assert math.isclose(
                kupiec_pvalue(100, count, alpha), expected.p_pof, rel_tol=5e-12
            )
    assert math.isclose(kupiec_pvalue(100, 5, 0.95), 1.0)
    assert math.isclose(
        kupiec_pvalue(100, 0, 0.99), math.erfc(math.sqrt(-100 * math.log(0.99)))
    )
    for bad in ("", "inf", "-inf", "nan", "not-a-return"):
        rows = "ret\n" + "1\n-1\n" * 125 + f"-5\n{bad}\n-9\n-10\n"
        with patch.object(plt, "savefig") as save:
            try:
                build_var_plot(io.StringIO(rows), "unused.png")
            except ValueError:
                pass
            else:
                raise AssertionError(f"Accepted invalid return {bad!r}")
            save.assert_not_called()
    for dates in [["2020-01-02", "2020-01-01"], ["2020-01-01"] * 2]:
        rows = "date,ret\n" + "".join(f"{d},0\n" for d in dates)
        try:
            rolling_forecasts(io.StringIO(rows), 0.99)
        except ValueError:
            continue
        raise AssertionError("Accepted out-of-order or duplicate dates")
    for header, row in (
        ("ret,ret", "0,-0.1"),
        ("date,date,ret", "20231201,20231202,0"),
    ):
        try:
            rolling_forecasts(io.StringIO(header + "\n" + row + "\n"), 0.99)
        except ValueError as error:
            assert "Duplicate" in str(error)
        else:
            raise AssertionError("Accepted two possible return series or calendars")
    flat = rolling_forecasts(io.StringIO("ret\n" + "1\n" * 251), 0.95)
    assert flat["exc"].iloc[-1] == 0  # A tie is not a breach.


def test_report_cli():
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / "returns.csv"
        chart = Path(tmp) / "results" / "loss.png"
        warmup = "ret\n" + "0.01\n-0.01\n" * 125
        source.write_text(warmup + "-0.02\n0\n-0.03\n0\n0.01\n")
        args = ["--returns-csv", str(source), "--output-png", str(chart)]
        output = io.StringIO()
        with redirect_stdout(output):
            main(args + ["--alpha", "0.95"])
        assert "95% VaR in 2 of 5 sessions" in output.getvalue()
        original = chart.read_bytes()
        assert original.startswith(b"\x89PNG\r\n\x1a\n")
        assert list(chart.parent.iterdir()) == [chart]

        # There is no scored observation in the first 250 rows.
        source.write_text(warmup)
        errors = io.StringIO()
        with redirect_stderr(errors):
            try:
                main(args)
            except SystemExit as exc:
                assert exc.code == 2
            else:
                raise AssertionError("The CLI accepted a warm-up window alone")
        assert "at least one observation to score" in errors.getvalue()
        assert chart.read_bytes() == original


def test_labelled_forecast():
    # The first scored loss must not enter its own threshold. An integer
    # YYYYMMDD column represents dates, not timestamps in nanoseconds.
    start = datetime.date(2023, 12, 1)
    dates = [start + datetime.timedelta(days=n) for n in range(252)]
    rows = "date,ret,label\n" + "".join(
        f"{d:%Y%m%d},{r},extra\n"
        for d, r in zip(dates, [0.01, -0.01] * 125 + [-0.03, 0.02])
    )
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        src = folder / "returns.csv"
        png = folder / "risk.png"
        out = folder / "forecast.csv"
        src.write_text(rows)
        args = [
            "--returns-csv",
            str(src),
            "--output-png",
            str(png),
            "--observations-csv",
            str(out),
        ]
        with redirect_stdout(io.StringIO()):
            main(args)
        with out.open(newline="") as f:
            daily = list(csv.DictReader(f))
        assert len(daily) == 2
        assert set(daily[0]) == {"session", "date", "ret", "loss", "var", "breach"}
        assert [r["date"] for r in daily] == [d.isoformat() for d in dates[250:]]
        assert [int(r["session"]) for r in daily] == [250, 251]
        assert [int(r["breach"]) for r in daily] == [1, 0]
        assert float(daily[0]["loss"]) == 0.03
        assert math.isclose(
            float(daily[0]["var"]), 0.01 * 2.3263478740408408 * math.sqrt(250 / 249)
        )
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        alias = folder / "also-returns.csv"
        os.link(src, alias)
        for target in [src, alias]:
            for command, opts in [
                (summarize, ["--csv", str(src), "--out", str(target)]),
                (main, [*args[:-1], str(target)]),
            ]:
                with redirect_stderr(io.StringIO()):
                    try:
                        command(opts)
                    except SystemExit as error:
                        assert error.code == 2
                    else:
                        raise AssertionError("A report replaced the input returns")
            for f, original in before.items():
                assert (folder / f).read_bytes() == original


if __name__ == "__main__":
    test_var_report()
    test_coverage_and_inputs()
    test_report_cli()
    test_labelled_forecast()
