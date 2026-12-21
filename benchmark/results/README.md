# CN–QCP 实测证据

[逐题结果](../README.md) · [逐输入实测与证据位置](../cn-qcp/cases.csv) · [各组成本](group-result-cost-index.md)

每组的 `result-cost.json` 记录不同阶段的测量。索引读取 `current_evaluation` 指定的执行记录，并核对两端主变体、源码、输入绑定、执行策略及故障预期。原始证据保留当时的工具链和预算。不同日期的记录不能合并成一次当前版本全量实跑。

- 主程序的 CN 与 QCP 验证结果只在组级列出。源码或规约更新后尚未重验的项目单独标注。
- Fulminate 优先使用逐例回执。若摘要只保留部分输入，则从其指向的原始运行记录核对源码、变体和输入。复用其他配对的测量需要显式的对齐记录。
- TeSpec 的 inline 和 modular 分列。共享的 QCP 执行以 `qcp_input_id` 和策略去重。历史 ITP、诊断重跑和成本仍可从组内回执追溯。

## 归档边界

[清理前快照](https://github.com/taylor-swift-13/TeSpec/tree/ffdc5fdb79aea1dc404bbc4bc8992173f7bdd932/benchmark)保留了旧论文批次、开发回归、离线求解和重放日志。早期报告中未改写的历史路径按该版本读取。`regression-history.json` 和 `spatial-smt-regressions/` 中少量原始目标与计时文件仍由组内证明或成本回执直接引用。新增回归数据保存到仓库外或 `.spectest/`。

## 历史归档校验

`python3 tools/benchmark/audit_archive.py` 独立核对历史迁移与证据清单。检查失败时返回非零并列出问题路径。当前旧登记表含 43 组，缺少 `queue_all` 与 `init_array`。迁移表中有 29 条记录没有目标路径，7 项当前文件和迁移时摘要不同，其中包含重新生成的路径索引。证据表的 806 项里有 4 项哈希不符，均位于 `historical/selection/qcp-migration/simple/`。这 4 项也在前述 7 项中。

- `evidence-batch5/report.json`
- `evidence-reverse-strategies/report.json`
- `proofs/report.json`
- `verification-index.json`

保留原始摘要与当前文件供核查。不可将这些差异计作通过审计的历史证据。校验当前 45 组的源码和输入使用 `python3 tools/benchmark/catalog.py`，不需要从旧归档重建数据。
