# init_array 评测结果与成本

当前 Auto **36/36 PASS**；QCP 主程序当前 **6/6 原始义务已证明**，假设审计及完整递归 coqchk 通过。

QCP 使用运行库已有地址、类型大小、函数外延性及命题外延性假设，不标为无假设证明。证明源由已有数组证明模板确定性调整，没有模型 CLI 调用；失败编译仍计费。

[原始 Goal](qcp/current-goal.v) · [最终证明](qcp/Candidate.v) · [逐目标假设与内核收据](qcp/current-proof.json)

306 次跨组回归全部符合各自预期；此前已判定的 305 次保持，translation12 modular 从 UNKNOWN 转为预期 FAIL。原生报告经源、输入、二进制及 Goal 哈希核对后复用，只重跑残余 Auto。

[原始父 VC 反例、回归与成本](../array_load/tespec/parent-model-repair.json) · [逐执行记录](tespec/current-executions.json)

成本范围分别计量。复用原生数据是已发生的性能测量，不能再次计作新增工作；本次共享 Auto 回归只在 array_load 计费。历史结果按冻结 Git 上下文解释，不冒充当前 ITP。

| 工具 | 策略 | 阶段 | 范围 | 次数 | 时间 s | 最大进程 RSS KiB | token |
|---|---|---|---|---:|---:|---:|---:|
| cn | — | 主程序验证 | unchanged_cn_source_receipt | — | 0.315271 | 44700.000000 | 0 |
| fulminate | — | 插桩、编译与首次执行 | unchanged_cn_source_receipt | — | 2.114022 | 44480.000000 | 0 |
| fulminate | — | 单独运行测试 | unchanged_cn_source_receipt | — | 0.071001 | 1132.000000 | 0 |
| qcp | — | native_generation | current_source | 1 | 0.051077 | 18124 | 0 |
| qcp | — | proof_authoring | current_source | 0 | 0 | — | 0 |
| qcp | — | coq_compile_audit | current_source | 4 | 7.539098 | 579728 | 0 |
| qcp | — | independent_kernel_check | current_source | 1 | 125.134232 | 1807556 | 0 |
| fulminate | — | pipeline | historical_0396_nonzero_store_control | 1 | 0.264721 | 44800 | 0 |
| fulminate | — | test | historical_0396_nonzero_store_control | 1 | 0.003002 | 1920 | 0 |
| z3 | — | semantic_witness | historical_0396_finite_one_char_state | 2 | 0.031376 | 29204 | 0 |
| tespec | inline | auto_layout | previous_boundary_repair_execution | 18 | 0.747417 | 18248 | 0 |
| tespec | inline | native | previous_boundary_repair_execution | 18 | 2.388178 | 21392 | 0 |
| tespec | inline | auto | previous_boundary_repair_execution | 11 | 1.750236 | 56004 | 0 |
| tespec | inline | itp | previous_boundary_repair_execution | 0 | 0 | — | 0 |
| tespec | modular | auto_layout | previous_boundary_repair_execution | 18 | 0.749086 | 18168 | 0 |
| tespec | modular | native | previous_boundary_repair_execution | 18 | 2.249607 | 21152 | 0 |
| tespec | modular | auto | previous_boundary_repair_execution | 6 | 0.499982 | 55172 | 0 |
| tespec | modular | itp | previous_boundary_repair_execution | 0 | 0 | — | 0 |
| tespec | — | auto_layout | regression_other_270_executions | 270 | 11.782903 | 20032 | 0 |
| tespec | — | auto_layout | earlier_measured_repair_batches | 612 | 26.938281 | 20032 | 0 |
| tespec | — | native | regression_other_270_executions | 270 | 33.377353 | 21188 | 0 |
| tespec | — | native | earlier_measured_repair_batches | 612 | 77.219518 | 21356 | 0 |
| tespec | — | auto | regression_other_270_executions | 28 | 2.493827 | 57804 | 0 |
| tespec | — | auto | earlier_measured_repair_batches | 90 | 9.523101 | 57960 | 0 |
| tespec | modular | auto_layout | initial_measured_diagnostic | 1 | 0.056452 | 17736 | 0 |
| tespec | modular | native | initial_measured_diagnostic | 1 | 0.566019 | 21088 | 0 |
| tespec | modular | auto_layout | remaining_variant_diagnostic | 1 | 0.055309 | 17728 | 0 |
| tespec | modular | native | remaining_variant_diagnostic | 1 | 0.576572 | 20640 | 0 |
| tespec | inline | auto_layout | current_execution | 18 | 0.767588 | 17988 | 0 |
| tespec | inline | native | current_execution | 18 | 2.430795 | 21304 | 0 |
| tespec | inline | auto | current_execution | 11 | 1.827497 | 55984 | 0 |
| tespec | inline | itp | current_execution | 0 | 0 | — | 0 |
| tespec | modular | auto_layout | current_execution | 18 | 0.777003 | 18104 | 0 |
| tespec | modular | native | current_execution | 18 | 2.306263 | 20972 | 0 |
| tespec | modular | auto | current_execution | 11 | 1.647125 | 65516 | 0 |
| tespec | modular | itp | current_execution | 0 | 0 | — | 0 |
| tespec | — | auto_layout | debug_attempts | 9 | 0.467957 | 17892 | 0 |
| tespec | — | native | debug_attempts | 9 | 4.323578 | 164608 | 0 |
| tespec | — | auto | debug_attempts | 3 | 0.358173 | 55740 | 0 |
| tespec | — | auto_layout | asan_validation | 36 | 1.585647 | 18092 | 0 |
| tespec | — | native | asan_validation | 36 | 12.392262 | 314544 | 0 |
| tespec | — | auto | asan_validation | 22 | 3.561383 | 65500 | 0 |
| tespec | — | auto_layout | modular_frame_other_270_regression | 270 | 14.856400 | 20032 | 0 |
| tespec | — | native | modular_frame_other_270_regression | 270 | 41.737314 | 21148 | 0 |
| tespec | — | auto | modular_frame_other_270_regression | 28 | 2.757715 | 58056 | 0 |
| qcp | — | proof_source_preparation | current_source | 1 | 0.022129 | 9980 | 0 |

[JSON](result-cost.json) · [CSV](result-cost.csv)

旧四工具归档标记保留原批次口径；Auto、主程序验证和测试 ITP 的完成情况分开报告。
