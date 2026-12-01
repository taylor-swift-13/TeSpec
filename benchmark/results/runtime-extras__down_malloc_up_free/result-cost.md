# runtime-extras__down_malloc_up_free 结果与成本

两种执行模式共 56 次，56 次符合预期。本轮按修改的文件哈希重测 28 次，复用 28 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|28 / 28|PASS 28|
|modular|28 / 28|PASS 28|

主程序 QCP 源码沿用既有验证记录。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|archived_cost|1|0.114747|44808.0|0|
|qcp|—|VC 生成与自动处理|archived_cost|1|0.016315|5572.0|0|
|qcp|—|agent 填写证明|archived_cost|1|—|—|—|
|qcp|—|Coq 编译与假设审计|archived_cost|1|—|—|—|
|qcp|—|独立内核检查|archived_cost|1|—|—|—|
|qcp|—|ITP 平均合计|archived_cost|1|—|—|—|
|qcp|—|vc_generation_and_automatic_processing|standalone_qcp|1|0.018494|7932|0|
|qcp|—|prior_invocations|standalone_qcp|1|0.002557|1920|0|
|fulminate|—|插桩、编译与首次执行|archived_cost|1|3.212338|44812.0|0|
|fulminate|—|单独运行测试|archived_cost|1|0.111912|1132.0|0|
|fulminate|—|pipeline|supplemental_measured_companion|1|0.313029|44828|0|
|fulminate|—|test|supplemental_measured_companion|1|0.004192|1920|0|
|fulminate|—|pipeline|supplemental_client_boundaries|4|0.328443|45472|0|
|fulminate|—|test|supplemental_client_boundaries|4|0.003581|1920|0|
|tespec|inline|auto_layout|current_contract_recheck|14|0.041560|18236|0|
|tespec|inline|native|current_contract_recheck|14|0.119967|21052|0|
|tespec|inline|auto|current_contract_recheck|0|—|—|0|
|tespec|modular|auto_layout|current_contract_recheck|14|0.042933|18140|0|
|tespec|modular|native|current_contract_recheck|14|0.124647|21128|0|
|tespec|modular|auto|current_contract_recheck|0|—|—|0|
|tespec|inline|auto_layout|unchanged_measurements|0|—|—|—|
|tespec|inline|native|unchanged_measurements|14|0.145958|21128|0|
|tespec|inline|auto|unchanged_measurements|0|—|—|0|
|tespec|modular|auto_layout|unchanged_measurements|0|—|—|—|
|tespec|modular|native|unchanged_measurements|14|0.148991|21040|0|
|tespec|modular|auto|unchanged_measurements|0|—|—|0|
|tespec|inline|auto_layout|translation_diagnostics|7|0.040797|18012|0|
|tespec|inline|native|translation_diagnostics|7|0.119352|21100|0|
|tespec|inline|auto|translation_diagnostics|1|0.090568|54144|0|
|tespec|modular|auto_layout|translation_diagnostics|7|0.041837|18136|0|
|tespec|modular|native|translation_diagnostics|7|0.121276|21184|0|
|tespec|modular|auto|translation_diagnostics|1|0.121560|57108|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)
