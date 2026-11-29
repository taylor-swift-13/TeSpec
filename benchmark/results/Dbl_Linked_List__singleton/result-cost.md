# Dbl_Linked_List__singleton 评测结果与成本

CN 原规约要求返回非空单节点。旧 QCP 允许 element=0 时返回 NULL；现已补上非空要求，并移除冗余 With e。CN、C 实现和 7 个实际参数值均未改变。

| 工具 | 当前结果 |
|---|---|
| CN | 复用源/依赖哈希匹配的主程序验证 |
| QCP | 新源码解析成功，生成 4 个原始 VC；完整证明、假设审计和独立内核检查待完成 |
| Fulminate | 原 7 个相同 CN 输入均 PASS，复用已有实测 |
| teSpec Auto inline | 本次实际重跑 7/7 PASS |
| teSpec Auto modular | 本次实际重跑 7/7 PASS |
| 测试 ITP | 原生无残余，无需调用；本次模型调用与 token 均为 0 |

空指针错误实现对照：旧 QCP 两模式均 PASS；修正规约后两模式均 FAIL；CN 插桩后置检查同样拒绝（退出码 2）。诊断尝试及其费用全部记录在同一[修正规约收据](tespec/contract-revision.json)。

旧 QCP 证书只属于旧源码。旧测试、ITP 和 QCP 成本按收据中的冻结 Git 引用保留，不计为新规约证明。当前四工具完整状态为未完成，不能用 14 个有限测试替代全称验证。

| 工具 | 策略 | 阶段 | 口径 | 覆盖/状态 | 时间 s | 单进程峰值 KiB | token |
|---|---|---|---|---|---:|---:|---:|
| cn | — | 主程序验证 | unchanged_cn_source_receipt | None/None MEASURED | 0.2657 | 47084.0000 | 0 |
| fulminate | — | 插桩、编译与首次执行 | unchanged_cn_source_receipt | None/None MEASURED | 2.2581 | 46784.0000 | 0 |
| fulminate | — | 单独运行测试 | unchanged_cn_source_receipt | None/None MEASURED | 0.0252 | 1140.0000 | 0 |
| tespec | inline | auto_layout | current_execution | 7/7 MEASURED | 0.6872 | 20024 | 0 |
| tespec | inline | native | current_execution | 7/7 MEASURED | 1.3593 | 21108 | 0 |
| tespec | inline | auto | current_execution | 0/0 NOT_REQUIRED | 0 | — | 0 |
| tespec | inline | auto_layout | spec_control | 2/2 MEASURED | 12.2226 | 550592 | 0 |
| tespec | inline | native | spec_control | 2/2 MEASURED | 0.2803 | 21436 | 0 |
| tespec | inline | auto | spec_control | 0/0 NOT_REQUIRED | 0 | — | 0 |
| tespec | inline | itp_model | current_execution | 0/0 NOT_REQUIRED | 0 | — | 0 |
| tespec | inline | itp_coq | current_execution | 0/0 NOT_REQUIRED | 0 | — | 0 |
| tespec | inline | itp_kernel | current_execution | 0/0 NOT_REQUIRED | 0 | — | 0 |
| tespec | modular | auto_layout | current_execution | 7/7 MEASURED | 0.6829 | 19976 | 0 |
| tespec | modular | native | current_execution | 7/7 MEASURED | 1.3180 | 21112 | 0 |
| tespec | modular | auto | current_execution | 0/0 NOT_REQUIRED | 0 | — | 0 |
| tespec | modular | auto_layout | spec_control | 2/2 MEASURED | 12.2625 | 550500 | 0 |
| tespec | modular | native | spec_control | 2/2 MEASURED | 0.2853 | 21372 | 0 |
| tespec | modular | auto | spec_control | 0/0 NOT_REQUIRED | 0 | — | 0 |
| tespec | modular | itp_model | current_execution | 0/0 NOT_REQUIRED | 0 | — | 0 |
| tespec | modular | itp_coq | current_execution | 0/0 NOT_REQUIRED | 0 | — | 0 |
| tespec | modular | itp_kernel | current_execution | 0/0 NOT_REQUIRED | 0 | — | 0 |
| qcp | — | native_generation | current_source_all_attempts | 2/2 MEASURED | 0.0237 | 7156 | 0 |
| qcp | — | proof_authoring | current_source | 0/1 PROOF_PENDING | — | — | 0 |
| qcp | — | coq_compile_audit | current_source | 0/1 PROOF_PENDING | — | — | 0 |
| qcp | — | independent_kernel_check | current_source | 0/1 PROOF_PENDING | — | — | 0 |
| fulminate | — | pipeline | spec_control_all_attempts | 2/2 MEASURED | 0.3778 | 46304 | 0 |
| fulminate | — | test | spec_control | 1/1 MEASURED | 0.0023 | 1916 | 0 |

[逐执行记录](tespec/current-executions.json) · [结构化结果与历史费用引用](result-cost.json) · [分阶段成本与分支计数](result-cost.csv)
