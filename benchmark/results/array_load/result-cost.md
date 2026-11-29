# array_load 评测结果与成本

当前 Auto **134/134 符合预期**：inline 67 PASS；modular 66 PASS、1 FAIL。原有 UNKNOWN 已消除。规约、输入和预期未改，没有调用 ITP。

CN/QCP 主程序及 Fulminate 复用未变来源的证据。ITP 旧批次保留原身份，不作为本轮重放。

306 次跨组回归全部符合各自预期；此前已判定的 305 次保持，translation12 modular 从 UNKNOWN 转为预期 FAIL。原生报告经源、输入、二进制及 Goal 哈希核对后复用，只重跑残余 Auto。

[原始父 VC 反例、回归与成本](../array_load/tespec/parent-model-repair.json) · [逐执行记录](tespec/current-executions.json)

成本范围分别计量。复用原生数据是已发生的性能测量，不能再次计作新增工作；本次共享 Auto 回归只在 array_load 计费。历史结果按冻结 Git 上下文解释，不冒充当前 ITP。

| 工具 | 策略 | 阶段 | 范围 | 次数 | 时间 s | 最大进程 RSS KiB | token |
|---|---|---|---|---:|---:|---:|---:|
| cn | — | 主程序验证 | archived_cost | — | 0.265422 | 46704.000000 | 0 |
| cn | — | 历史拒绝与兼容诊断 | archived_cost | — | 1.554959 | 52076.000000 | 0 |
| qcp | — | VC 生成与自动处理 | archived_cost | — | 0.016120 | 6084.000000 | 0 |
| qcp | — | agent 填写证明 | archived_cost | — | 56.953000 | 192324.000000 | 96252 |
| qcp | — | Coq 编译与假设审计 | archived_cost | — | 3.151975 | 584132.000000 | 0 |
| qcp | — | 独立内核检查 | archived_cost | — | 127.868824 | 2085756.000000 | 0 |
| qcp | — | ITP 平均合计 | archived_cost | — | 187.973799 | 2085756.000000 | 96252 |
| fulminate | — | 插桩、编译与首次执行 | archived_cost | — | 17.764317 | 45540.000000 | 0 |
| fulminate | — | 单独运行测试 | archived_cost | — | 0.227294 | 1136.000000 | 0 |
| fulminate | — | 历史及修复：插桩/编译/首次执行 | archived_cost | — | 27.148106 | 46424.000000 | 0 |
| fulminate | — | 历史及修复：独立测试 | archived_cost | — | 0.478220 | 1136.000000 | 0 |
| fulminate | — | CN兼容诊断：插桩/编译/首次执行 | archived_cost | — | 1.325315 | 46988.000000 | 0 |
| fulminate | — | CN兼容诊断：独立测试 | archived_cost | — | 0.019244 | 1200.000000 | 0 |
| tespec | inline | native | historical_f08_route_execution | 67 | 8.956107 | 21156 | 0 |
| tespec | inline | auto | historical_f08_route_execution | 2 | 0.214139 | 56152 | 0 |
| tespec | inline | itp_model | historical_f08_route_execution | 2 | 110.345000 | 164908.000000 | 95696 |
| tespec | inline | itp_coq | historical_f08_route_execution | 2 | 14.328413 | 570180 | 0 |
| tespec | inline | itp_kernel | historical_f08_route_execution | 2 | 0 | — | 0 |
| tespec | modular | native | historical_f08_route_execution | 67 | 8.947393 | 21184 | 0 |
| tespec | modular | auto | historical_f08_route_execution | 2 | 0.394678 | 57816 | 0 |
| tespec | modular | itp_model | historical_f08_route_execution | 2 | 56.531000 | 162124.000000 | 81560 |
| tespec | modular | itp_coq | historical_f08_route_execution | 2 | 12.035924 | 564532 | 0 |
| tespec | modular | itp_kernel | historical_f08_route_execution | 2 | 151.124027 | 1878828 | 0 |
| tespec | modular | layout_prepare | fresh_auto_remaining | 1 | 0.063133 | 17628 | 0 |
| tespec | modular | native | fresh_auto_remaining | 1 | 0.208164 | 20836 | 0 |
| tespec | modular | auto | fresh_auto_remaining | 1 | 0.342535 | 57892 | 0 |
| tespec | inline | auto | auto_on_itp_roots | 2 | 0.230752 | 56064 | 0 |
| tespec | modular | auto | auto_on_itp_roots | 2 | 0.404420 | 57920 | 0 |
| fulminate | — | pipeline | supplemental_archived_array_load2 | 6 | 1.591155 | 45080 | 0 |
| fulminate | — | test | supplemental_archived_array_load2 | 6 | 0.016854 | 1136 | 0 |
| fulminate | — | pipeline | supplemental_measured_companion | 3 | 1.030557 | 45100 | 0 |
| fulminate | — | test | supplemental_measured_companion | 3 | 0.012189 | 1920 | 0 |
| fulminate | — | pipeline | supplemental_client_boundaries | 7 | 2.542729 | 50664 | 0 |
| fulminate | — | test | supplemental_client_boundaries | 7 | 0.029614 | 1920 | 0 |
| tespec | inline | layout_prepare | latest_native_matrix | 17 | 1.084877 | 18180 | 0 |
| tespec | inline | batch_auto | latest_native_matrix | 2 | 0.230118 | 55828 | 0 |
| tespec | inline | native | latest_native_matrix | 67 | 3.920858 | 21172 | 0 |
| tespec | inline | auto | latest_same_input_and_vc | 2 | 0.369716 | 55768 | 0 |
| tespec | inline | itp_model | latest_same_input_and_vc | 2 | 254.155000 | 166328.000000 | 97083 |
| tespec | inline | itp_coq | latest_same_input_and_vc | 2 | 31.016668 | 570472 | 0 |
| tespec | inline | itp_kernel | latest_same_input_and_vc | 2 | 0 | — | 0 |
| tespec | inline | auto | same_input_profile_recheck_a21f363a | 2 | 0.247721 | 56080 | 0 |
| tespec | modular | layout_prepare | latest_native_matrix | 17 | 1.053820 | 18156 | 0 |
| tespec | modular | batch_auto | latest_native_matrix | 2 | 0.452119 | 57892 | 0 |
| tespec | modular | native | latest_native_matrix | 67 | 4.094195 | 21176 | 0 |
| tespec | modular | auto | latest_same_input_and_vc | 2 | 0.653855 | 57936 | 0 |
| tespec | modular | itp_model | latest_same_input_and_vc | 2 | 243.641000 | 328816.000000 | 110264 |
| tespec | modular | itp_coq | latest_same_input_and_vc | 2 | 21.766428 | 564248 | 0 |
| tespec | modular | itp_kernel | latest_same_input_and_vc | 2 | 249.857550 | 1874192 | 0 |
| tespec | modular | auto | same_input_profile_recheck_a21f363a | 2 | 0.432657 | 58140 | 0 |
| tespec | modular | auto | source_transition_diagnostic | 1 | 0.444692 | 57756 | 0 |
| tespec | modular | auto | additional_budget_diagnostic | 1 | 0.387116 | 57624 | 0 |
| tespec | inline | native | reused_native_performance | 67 | 12.312796 | 21148 | 0 |
| tespec | inline | auto | fresh_auto_increment | 2 | 0.224861 | 56120 | 0 |
| tespec | modular | native | reused_native_performance | 67 | 12.308899 | 21140 | 0 |
| tespec | modular | auto | fresh_auto_increment | 2 | 0.461095 | 60012 | 0 |
| tespec | — | auto | parent_model_final_regression | 46 | 5.878378 | 65484 | 0 |
| tespec | — | auto | parent_model_preliminary_regression | 50 | 6.291637 | 65372 | 0 |
| tespec | — | auto | parent_model_intermediate_regression | 50 | 6.405774 | 65408 | 0 |
| tespec | — | auto | parent_model_entry_guard_validation | 50 | 6.243635 | 65596 | 0 |

[JSON](result-cost.json) · [CSV](result-cost.csv)

旧四工具归档标记保留原批次口径；Auto、主程序验证和测试 ITP 的完成情况分开报告。
