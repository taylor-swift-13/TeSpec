# init_array 评测结果与成本

本次修复 teSpec 的通用边界 VC 调度与原生结果归并，不修改 CN/QCP 源码、二进制、输入或预期。init_array2 六次 modular UNKNOWN 已全部变为 PASS。

| 范围 | 当前结果 |
|---|---|
| init_array2 inline / modular | 实际重跑 12/12 PASS；5 个 modular 残余交给 Auto 解出，空数组原生原始 VC 已全部有效，复核后直接 PASS，不调用后端 |
| 全组 inline | 18/18 PASS |
| 全组 modular | 7 PASS、11 UNKNOWN；剩余来自另外两个源码变体，未算通过 |
| 新版最终回归 | 306 次：6 UNKNOWN→PASS，其余 300 次判定不变；已有 281 份 Goal 哈希和全部原生分支计数均与基线一致，其余 25 次原本就未生成 Goal |
| 单元/集成测试 | 113 项，3 项按环境跳过，0 失败 |
| QCP 全称证明 | 源码及 6 个原始 VC 未变；完整 Coq 证明/审计/独立内核检查仍待完成 |
| ITP / 模型 | 本轮未调用，新增 token=0；不重绑旧报告上的 ITP 结论 |

原始 VC、父义务覆盖和原生状态保留在[修复收据](tespec/boundary-repair.json)。没有残余的空数组只复核已有原生证据；中断、真实资源/展开上限、缺失根映射、未决阶段或损坏文件仍不提升为 PASS。共享调度入口修正没有改变 ITP 证明规则。

当前 36 次、额外 270 次回归、前两批测量和首次诊断分别计费。先前规约对照费用按历史口径保留，不当作新版结果。两次进程内开发探查没有采样 RSS，收据中显式留空，不进入受控效率比较；当前受控测量的阶段时间和峰值均完整。

| 工具 | 策略 | 阶段 | 口径 | 状态/覆盖 | 时间 s | 单进程峰值 KiB | token |
|---|---|---|---|---|---|---:|---:|
| cn | — | 主程序验证 | unchanged_cn_source_receipt | MEASURED None/None | 0.3153 | 44700.0000 | 0 |
| fulminate | — | 插桩、编译与首次执行 | unchanged_cn_source_receipt | MEASURED None/None | 2.1140 | 44480.0000 | 0 |
| fulminate | — | 单独运行测试 | unchanged_cn_source_receipt | MEASURED None/None | 0.0710 | 1132.0000 | 0 |
| qcp | — | native_generation | current_source | MEASURED 1/1 | 0.0511 | 18124 | 0 |
| qcp | — | proof_authoring | current_source | PROOF_PENDING 0/1 | — | — | 0 |
| qcp | — | coq_compile_audit | current_source | PROOF_PENDING 0/1 | — | — | 0 |
| qcp | — | independent_kernel_check | current_source | PROOF_PENDING 0/1 | — | — | 0 |
| fulminate | — | pipeline | historical_0396_nonzero_store_control | MEASURED 1/1 | 0.2647 | 44800 | 0 |
| fulminate | — | test | historical_0396_nonzero_store_control | MEASURED 1/1 | 0.0030 | 1920 | 0 |
| z3 | — | semantic_witness | historical_0396_finite_one_char_state | MEASURED 2/2 | 0.0314 | 29204 | 0 |
| tespec | inline | auto_layout | current_execution | MEASURED 18/18 | 0.7474 | 18248 | 0 |
| tespec | inline | native | current_execution | MEASURED 18/18 | 2.3882 | 21392 | 0 |
| tespec | inline | auto | current_execution | MEASURED 11/11 | 1.7502 | 56004 | 0 |
| tespec | inline | itp | current_execution | NOT_RUN 0/None | 0 | — | 0 |
| tespec | modular | auto_layout | current_execution | MEASURED 18/18 | 0.7491 | 18168 | 0 |
| tespec | modular | native | current_execution | MEASURED 18/18 | 2.2496 | 21152 | 0 |
| tespec | modular | auto | current_execution | MEASURED 6/6 | 0.5000 | 55172 | 0 |
| tespec | modular | itp | current_execution | NOT_RUN 0/None | 0 | — | 0 |
| tespec | — | auto_layout | regression_other_270_executions | MEASURED 270/270 | 11.7829 | 20032 | 0 |
| tespec | — | auto_layout | earlier_measured_repair_batches | MEASURED 612/612 | 26.9383 | 20032 | 0 |
| tespec | — | native | regression_other_270_executions | MEASURED 270/270 | 33.3774 | 21188 | 0 |
| tespec | — | native | earlier_measured_repair_batches | MEASURED 612/612 | 77.2195 | 21356 | 0 |
| tespec | — | auto | regression_other_270_executions | MEASURED 28/28 | 2.4938 | 57804 | 0 |
| tespec | — | auto | earlier_measured_repair_batches | MEASURED 90/90 | 9.5231 | 57960 | 0 |
| tespec | modular | auto_layout | initial_measured_diagnostic | MEASURED 1/1 | 0.0565 | 17736 | 0 |
| tespec | modular | native | initial_measured_diagnostic | MEASURED 1/1 | 0.5660 | 21088 | 0 |
| tespec | modular | auto_layout | remaining_variant_diagnostic | MEASURED 1/1 | 0.0553 | 17728 | 0 |
| tespec | modular | native | remaining_variant_diagnostic | MEASURED 1/1 | 0.5766 | 20640 | 0 |

[逐执行记录](tespec/current-executions.json) · [结构化结果与历史成本](result-cost.json) · [时间、峰值、token 和分支表](result-cost.csv)
