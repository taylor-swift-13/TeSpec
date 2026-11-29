# init_array 评测结果与成本

当前 teSpec Auto：**36/36 PASS**，inline 与 modular 各 18/18，无 ITP。源码、输入及预期未改。

| 工具 | 当前结果 |
|---|---|
| CN | 主程序验证通过，复用未变源的证据 |
| QCP | 已生成修订源的 6 个原始义务；全称证明、审计与内核检查仍待补齐 |
| Fulminate | 18/18，复用未变 CN 源及输入的证据 |
| teSpec Auto inline | 18/18 PASS |
| teSpec Auto modular | 18/18 PASS |

这次消除原有 11 次 UNKNOWN：modular 状态传递复用 QCP 的部分不变式补全，保留未消费的参数资源；反向数组剩余义务由 Auto 对有界符号索引穷尽求解。循环当前值仍为符号值，不重新采样，也不把入口值当作被修改变量的当前值。所有原始证明义务保留。

306 次 Release 跨组回归中，此前已判定的 294 次全部保持；11 次 UNKNOWN 转为 PASS，array_load 原有 1 次 UNKNOWN 保留。281 对已有 Goal 中 7 对随修复改变，11 次原先无 Goal 的中止执行取得完整 Goal；没有丢失原有 Goal。

[修复、原始 VC、范围覆盖及分阶段成本](tespec/modular-frame-repair.json) · [逐执行记录](tespec/current-executions.json)

下表按成本范围分别计费。current_execution 为本次正式性能；debug_attempts、asan_validation 和 regression 为额外实际工作，不能混作本组性能。previous_boundary_repair_execution 及其他旧范围保留前次实际开销；旧批次证据按 cd3f83eb52 的 Git 上下文解释，不绑定本次新矩阵。测试与开发探测不作为受控性能测量；没有采集的 RSS 不补零。

| 工具 | 策略 | 阶段 | 范围 | 次数 | 时间 s | 最大进程 RSS KiB | token |
|---|---|---|---|---:|---:|---:|---:|
| cn | — | 主程序验证 | unchanged_cn_source_receipt | — | 0.315271 | 44700.000000 | 0 |
| fulminate | — | 插桩、编译与首次执行 | unchanged_cn_source_receipt | — | 2.114022 | 44480.000000 | 0 |
| fulminate | — | 单独运行测试 | unchanged_cn_source_receipt | — | 0.071001 | 1132.000000 | 0 |
| qcp | — | native_generation | current_source | 1 | 0.051077 | 18124 | 0 |
| qcp | — | proof_authoring | current_source | 0 | — | — | 0 |
| qcp | — | coq_compile_audit | current_source | 0 | — | — | 0 |
| qcp | — | independent_kernel_check | current_source | 0 | — | — | 0 |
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

历史结果不作为修订源的当前证明。QCP 全称证明缺口仍使本组不能计为“四工具全部完成”。

[JSON](result-cost.json) · [CSV](result-cost.csv)
