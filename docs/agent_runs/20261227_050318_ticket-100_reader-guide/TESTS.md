# Checks on one Mac

- Fresh public source and pinned submodules. Python 3.12.2 installation
  succeeded and the installed diagnostic reported zero failures in 480 rows.
- The README example printed 1.901941, 0.990050, −3.785898 and 0.990050 for
  price, delta, calendar theta and the one-unit move.
- The native BlackScholes and PortfolioRisk filter passed 16 tests.
- The interactive calculations were compared with offline references in
  10,080 comparisons. The largest absolute difference was below 8e−14.
  The layout sweep covered four widths down to 320 pixels and 1,920
  render checks.
- Doxygen initially lacked a TeX dependency. With newunicodechar available,
  the log was empty and all four formula images were generated. The entry
  pages loaded at 390 and 1,280 pixels. Both links from the rendered README
  test opened the interactive page, one per viewport. A menu-label width
  warning concerned the collapsed navigation control. Neither page overflowed.

These are local smoke checks. The guide does not certify a hosted docs
deployment or change the published wheel.
