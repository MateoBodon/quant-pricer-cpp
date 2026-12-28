# Local checks

| Check | Observed result |
| --- | --- |
| Fresh public clone, new virtual environment and `pip install .` with submodules | CPython 3.12.2, NumPy 2.5.5, import from the new environment |
| README native build, OpenMP off | All 18 selected Black–Scholes and portfolio tests passed |
| README Python checks | 0 of 480 deterministic rows failed. Both fractional-day tests passed |
| README call and one-unit shock | `1.901941 0.990050 -3.785898 0.990050` |
| Guide's 1.375-day vega example with installed binding | `4.330163 3.219876 4.330163` |
| Release build with OpenMP and Python enabled | 77 of 77 FAST tests passed |
| Separate locally built wheel, CPython 3.12.2, NumPy 2.5.0 and QuantLib 1.42.1 | All 15 suite commands succeeded. These included 40 unittest cases, the smoke program and the deterministic regression |
| Additional comparisons with QuantLib | 60 positions, 72 scenario cells and 192 continuous-time vegas passed |
| Five extreme call inputs and their five mirrored puts | All ten installed theta outputs agreed with the decimal values within relative tolerance `1e-13` |
| Doxygen 1.15.0 and local Chromium preview of the Pages layout | API home, README, two case studies, portfolio contract and offline calculator fit at widths 320, 390 and 1280. Local guide links and embedded images resolved |

The builds ran on an arm64 Mac. These cases do not establish portability or throughput.

## Failed checks that changed this work

- An initial partial checkout omitted fixtures or supporting files for eight FAST checks. Restoring the matching tracked support files fixed the setup. The final count includes an added native tie test and registration of the Python fractional regression.
- The installed-suite list had drifted from the contract test. One of four assertions failed. After registering both diagnostics in the expected sequence, all four passed. The list check and the real installed commands were both run.
- Formatting checks found import spacing in the fractional test. Only whitespace changed there. The final checks passed.
- The generated API landing table exceeded a 320-pixel phone viewport by 260 pixels. Two short usage examples now give both API names. The guide styling wraps long inline code. Browser checks covered the resulting API page and the five related pages above.
