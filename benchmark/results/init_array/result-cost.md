# init_array 评测结果与成本

本次仅修正 init_array2 的循环不变式翻译：CN 只要求前缀已初始化，旧 QCP 额外要求全零；现用存在列表 al 表示任意内容，并显式保留 p、n 不变。函数前后条件、CN、C 实现、输入和预期均未改。

| 当前范围 | 结果 |
|---|---|
| 本次重跑 init_array2 inline | 6/6 PASS |
| 本次重跑 init_array2 modular | 6 UNKNOWN，原因均为 modular_boundary_frame_unknown；原有问题，未计成功，Auto 未进入 |
| 另外两个源码变体 | 复用哈希匹配的 24 次已有执行，不宣称本次已审查其全部规约 |
| 全组当前 Auto | inline 18/18 PASS；modular 1 PASS、17 UNKNOWN |
| CN / Fulminate 正例 | 原源码与输入未变，复用主程序验证及 18 条有限测试证据 |
| 新 QCP 全称证明 | 原生生成成功，共 6 个原始 VC；Coq 证明、假设审计和独立内核检查待完成 |
| 新 ITP / 模型调用 | 本次未调用，实际 token 为 0；不转移旧目标证明 |

非零写入对照：将 p[j]=0 改成 p[j]=1 后，CN 和修正后的 inline Auto 均 PASS；旧 inline 与两个 modular 对照均 UNKNOWN，不能当作成功检出。另用单字节状态 j=n=1、已拥有值 1 的初始化内存验证：CN/新不变式状态 SAT，旧全零约束 UNSAT。该有限见证用于说明加强关系，不代替完整跨逻辑等价证明。

本组仅保留一个活动执行矩阵、成本表、修正收据和新原始 Goal。历史费用/旧证书按冻结提交引用；24 条复用记录已在当前费用内，不能重复相加。

| 工具 | 策略 | 阶段 | 口径 | 状态/覆盖 | 时间 s | 单进程峰值 KiB | token |
|---|---|---|---|---|---:|---:|---:|
| cn | — | 主程序验证 | unchanged_cn_source_receipt | MEASURED None/None | 0.3153 | 44700.0000 | 0 |
| fulminate | — | 插桩、编译与首次执行 | unchanged_cn_source_receipt | MEASURED None/None | 2.1140 | 44480.0000 | 0 |
| fulminate | — | 单独运行测试 | unchanged_cn_source_receipt | MEASURED None/None | 0.0710 | 1132.0000 | 0 |
| tespec | inline | auto_layout | current_mixed_source_cohort | MEASURED 6/6 | 0.2732 | 17796 | 0 |
| tespec | inline | native | current_mixed_source_cohort | MEASURED 18/18 | 2.9691 | 21312 | 0 |
| tespec | inline | auto | current_mixed_source_cohort | MEASURED 11/11 | 2.0153 | 56116 | 0 |
| tespec | inline | auto_layout | nonzero_store_control | MEASURED 2/2 | 0.0852 | 17736 | 0 |
| tespec | inline | native | nonzero_store_control | MEASURED 2/2 | 0.2486 | 21056 | 0 |
| tespec | inline | auto | nonzero_store_control | MEASURED 2/2 | 0.2246 | 54376 | 0 |
| tespec | inline | itp | changed_source | DEFERRED_BY_USER 0/5 | — | — | 0 |
| tespec | modular | auto_layout | current_mixed_source_cohort | MEASURED 6/6 | 0.2575 | 18000 | 0 |
| tespec | modular | native | current_mixed_source_cohort | MEASURED 18/18 | 2.7977 | 21132 | 0 |
| tespec | modular | auto | current_mixed_source_cohort | MEASURED 1/1 | 0.0897 | 51972 | 0 |
| tespec | modular | auto_layout | nonzero_store_control | MEASURED 2/2 | 0.0848 | 17780 | 0 |
| tespec | modular | native | nonzero_store_control | MEASURED 2/2 | 0.2616 | 21084 | 0 |
| tespec | modular | auto | nonzero_store_control | NOT_REQUIRED 0/0 | 0 | — | 0 |
| tespec | modular | itp | changed_source | DEFERRED_BY_USER 0/0 | — | — | 0 |
| qcp | — | native_generation | current_source | MEASURED 1/1 | 0.0511 | 18124 | 0 |
| qcp | — | proof_authoring | current_source | PROOF_PENDING 0/1 | — | — | 0 |
| qcp | — | coq_compile_audit | current_source | PROOF_PENDING 0/1 | — | — | 0 |
| qcp | — | independent_kernel_check | current_source | PROOF_PENDING 0/1 | — | — | 0 |
| fulminate | — | pipeline | nonzero_store_control | MEASURED 1/1 | 0.2647 | 44800 | 0 |
| fulminate | — | test | nonzero_store_control | MEASURED 1/1 | 0.0030 | 1920 | 0 |
| z3 | — | semantic_witness | finite_one_char_state | MEASURED 2/2 | 0.0314 | 29204 | 0 |

[逐执行记录](tespec/current-executions.json) · [结构化结果与历史费用](result-cost.json) · [分阶段时间、RSS、token 与分支](result-cost.csv) · [规约修正与对照证据](tespec/contract-revision.json)
