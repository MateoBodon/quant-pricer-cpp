# Reading the report

The signed-out archive at the parent revision cut the first
comparison off at `max` at both 1,366 and 390 pixels. The four
reference prices, both sets of absolute errors and the per-contract
intervals were checked against the [input](../../artifacts/tri_engine_agreement.csv).

The [snapshot test](../../../tests/test_metrics_snapshot_fast.py)
rebuilt the report from the checked-in files. Both maximum errors
survived conversion from GitHub-flavored Markdown to HTML. The
recomputed JSON values matched the parent on those inputs apart from
the report timestamp. The benchmark protocol tests and data policy
check also passed.

Additional checks covered missing, negative and nonfinite standard
errors, an absent price, incomplete source labels, the volatility
unit, and the order of the native benchmark columns. The command
rejected a negative standard error and preserved the previous Markdown,
JSON and manifest bytes.

The native column check uses controlled inputs. No new timing run
or market evaluation was part of this change.
