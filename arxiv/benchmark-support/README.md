# Benchmark historical support

`selection/` preserves the previous CN/QCP migration scripts, historical inputs and proof sources byte for byte (apart from explicitly updated policy documentation). The active [CN–QCP catalog](../../benchmark/cn-qcp/README.md) indexes the plans in `benchmark/programs/<group>/`.

Original upstream files live in `arxiv/fulminate-cn/`. Archived reports retain their original path strings and hashes. Resolve those paths through `path-map.json` or the current `benchmark/results/evidence.json`; do not rewrite signed/hashed proof receipts or reuse a result for different source/spec/input.

Historical scripts expect their original directory layout. `python3 tools/benchmark/audit_archive.py` checks references before creating an isolated temporary copy for legacy validators. See the [known archive gaps](../../benchmark/results/README.md#历史归档校验). Do not run archive generators directly in this relocated directory. The old materializer `build_program_groups.py` targets the historical registry. Validate active plans with `python3 tools/benchmark/catalog.py`.

All execution result bundles, logs and statistics now live under `benchmark/results/`. Exact file relocations are in `benchmark/results/relocation-map.json`; archive auditing reconstructs the original layout from both locations.
