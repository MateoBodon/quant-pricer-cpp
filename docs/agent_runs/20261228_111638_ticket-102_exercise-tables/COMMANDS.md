# Local checks

The example used an existing installed binding. The Doxygen build and
Markdown preview used the proposed guide. Documentation checks used
the proposed files in a separate index.

```sh
python -B python/examples/check_american_exercise.py
doxygen Doxyfile
pandoc -f gfm -t html5 --wrap=none docs/product/AMERICAN_EXERCISE.md
python -B tests/test_docs_sanity_fast.py
pre-commit run --files PROGRESS.md docs/product/AMERICAN_EXERCISE.md docs/tickets/ticket-102_exercise-tables.md docs/agent_runs/20261228_111638_ticket-102_exercise-tables/*
```

Inspect both exercise decisions and the full signed error in each row
at 320, 390 and 1366 CSS pixels. Compare the values with the example
output. Compute the difference before rounding the prices.
