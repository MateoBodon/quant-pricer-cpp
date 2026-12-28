# Verification

- The installed example returned 34 with early exercise and 24 for a
  commitment to wait until expiry. At year one, waiting is worth 50 at
  the low node and 10 at the high node. The holder exercises for 75 at
  the low node.
- All three printed grid prices and signed errors matched. At 321 nodes
  the error is +0.006249 when subtraction precedes rounding.
- Doxygen built without warnings. In a local Markdown preview at 320 px,
  the old tables needed 326 and 290 px inside a 254 px column. The new
  decisions and prices fit. Both renderings also fit at 390 and 1366 px.
- At 320 px the first GitHub preview clipped the last column of the
  failure table. The revised list keeps each field name intact in local
  Markdown and Doxygen previews at all three widths. The hosted revision
  still needs a check.
- The documentation sanity test and applicable pre-commit hooks passed
  on the proposed files. No fresh native build, benchmark or full test
  suite was needed for this layout change.
