# Local repository reports

<a name="toolsagentic"></a>

These scripts collect information from the current Git checkout.
Reports can contain file names, commit messages, local paths and
uncommitted changes. Inspect the contents before sharing them.

- [Repository snapshot](repo_snapshot.py) writes the tracked file list,
  branch and recent history to `docs/_generated/repo_snapshot.md`.
- [Project state](project_state_refresh.py) fills missing templates and
  writes status, history and diffs under `project_state/_generated`.
  Use `--zip` to create a dated archive in `docs/_bundles`.
- [Review bundle](gpt_bundle.py) collects the snapshot, status and
  selected changes into a ZIP under `artifacts/_local/gpt_bundles`.
  It can temporarily stash changes, including untracked files.

To see the bundle destination and how the script would handle a dirty
working tree, run the following from the repository root.

```sh
python tools/agentic/gpt_bundle.py --self-check
```

Use `--no-stash` to leave the working tree in place when creating a
bundle. The [tracking policy](../../TRACKING_POLICY.md) defines where
to keep local reports.
