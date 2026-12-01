# array_load 结果与成本

两种执行模式共 134 次，127 次符合预期。本轮按修改的文件哈希重测 98 次，复用 36 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|67 / 67|PASS 67|
|modular|60 / 67|PASS 60、UNKNOWN 7|

主程序 QCP 源码沿用既有验证记录。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|archived_cost|1|0.265422|46704.0|0|
|cn|—|历史拒绝与兼容诊断|archived_cost|1|1.554959|52076.0|0|
|qcp|—|VC 生成与自动处理|archived_cost|1|0.016120|6084.0|0|
|qcp|—|agent 填写证明|archived_cost|1|56.953000|192324.0|96252|
|qcp|—|Coq 编译与假设审计|archived_cost|1|3.151975|584132.0|0|
|qcp|—|独立内核检查|archived_cost|1|127.868824|2085756.0|0|
|qcp|—|ITP 平均合计|archived_cost|1|187.973799|2085756.0|96252|
|fulminate|—|插桩、编译与首次执行|archived_cost|1|17.764317|45540.0|0|
|fulminate|—|单独运行测试|archived_cost|1|0.227294|1136.0|0|
|fulminate|—|历史及修复：插桩/编译/首次执行|archived_cost|1|27.148106|46424.0|0|
|fulminate|—|历史及修复：独立测试|archived_cost|1|0.478220|1136.0|0|
|fulminate|—|CN兼容诊断：插桩/编译/首次执行|archived_cost|1|1.325315|46988.0|0|
|fulminate|—|CN兼容诊断：独立测试|archived_cost|1|0.019244|1200.0|0|
|fulminate|—|pipeline|supplemental_archived_array_load2|6|0.265192|45080|0|
|fulminate|—|test|supplemental_archived_array_load2|6|0.002809|1136|0|
|fulminate|—|pipeline|supplemental_measured_companion|3|0.343519|45100|0|
|fulminate|—|test|supplemental_measured_companion|3|0.004063|1920|0|
|fulminate|—|pipeline|supplemental_client_boundaries|7|0.363247|50664|0|
|fulminate|—|test|supplemental_client_boundaries|7|0.004231|1920|0|
|tespec|inline|auto_layout|current_contract_recheck|49|0.042592|18212|0|
|tespec|inline|native|current_contract_recheck|49|0.133020|21184|0|
|tespec|inline|auto|current_contract_recheck|0|—|—|0|
|tespec|modular|auto_layout|current_contract_recheck|49|0.043077|18184|0|
|tespec|modular|native|current_contract_recheck|49|0.133875|21176|0|
|tespec|modular|auto|current_contract_recheck|7|0.200843|59008|0|
|tespec|inline|auto_layout|unchanged_measurements|18|0.060658|18020|0|
|tespec|inline|native|unchanged_measurements|18|0.178444|20920|0|
|tespec|inline|auto|unchanged_measurements|0|—|—|0|
|tespec|modular|auto_layout|unchanged_measurements|18|0.059712|18188|0|
|tespec|modular|native|unchanged_measurements|18|0.179418|21020|0|
|tespec|modular|auto|unchanged_measurements|0|—|—|0|
|tespec|inline|auto_layout|translation_diagnostics|193|0.042562|18220|0|
|tespec|inline|native|translation_diagnostics|193|0.136023|21160|0|
|tespec|inline|auto|translation_diagnostics|24|0.135175|55828|0|
|tespec|modular|auto_layout|translation_diagnostics|193|0.042860|18244|0|
|tespec|modular|native|translation_diagnostics|193|0.133786|21192|0|
|tespec|modular|auto|translation_diagnostics|25|0.278032|60192|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)

7 个客户端的 inline 全部 PASS。modular 使用仅归还所有权的读函数规约，允许第一次调用返回 1，预期为 FAIL。Auto 对完整父 VC 仍给出 UNKNOWN。单独配对的 10 份读函数规约共 120 次测试均 PASS。[帮助函数配对证据](evidence/contract-alignment.json)
