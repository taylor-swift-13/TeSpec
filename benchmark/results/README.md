# CN–QCP 实测证据

[逐题结果](../README.md) · [逐输入实测与证据位置](../cn-qcp/cases.csv) · [各组成本](group-result-cost-index.md)

[Auto 本轮对比](auto.md)和[批次摘要](auto.json)汇总每组 `auto.json`。逐题页面、三张 CSV 和组级数字都取自这些逐次回执。以 `(qcp_input_id, strategy)` 为统计单位，执行结束、符合预期、主程序全称验证和历史工具测量齐全分别列出。

每组的 `result-cost.json`、`result-cost.md` 与 `group-result-cost-index.*` 是较早阶段的档案。旧版的 `complete` 和 `latest_complete` 包含其他工具或成本的可用性，不能代替本轮判定。历史对照只读各组 `latest_results` 中的 Auto 计数，并核对异常清单。原始证据保留对应工具链和预算。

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
