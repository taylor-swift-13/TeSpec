# Benchmark archives

- `fulminate-cn/`: the [pinned CN Tutorial snapshot](benchmark-support/selection/fulminate-source-lock.json) with 76 C inputs and their dependencies.
- `benchmark-support/`: historical CN/QCP input programs, migration scripts and formal proof sources. Results, execution logs and measurements are under `benchmark/results/`.

The [paired benchmark](../benchmark/README.md) links each input to its source and observed results. Run `python3 tools/benchmark/catalog.py` to check the source lock, active plans and evidence.

Historical paths use `benchmark-support/path-map.json` and `benchmark/results/relocation-map.json`. See [archive limitations](../benchmark/results/README.md) before replaying old reports.
