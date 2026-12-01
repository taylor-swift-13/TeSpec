# runtime-extras__same_func_malloc_free 结果与成本

两种执行模式共 42 次，42 次符合预期。本轮按修改的文件哈希重测 28 次，复用 14 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|21 / 21|PASS 21|
|modular|21 / 21|PASS 21|

主程序 QCP 源码沿用既有验证记录。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|archived_cost|1|0.114822|44836.0|0|
|qcp|—|VC 生成与自动处理|archived_cost|1|0.016322|6016.0|0|
|qcp|—|agent 填写证明|archived_cost|1|—|—|—|
|qcp|—|Coq 编译与假设审计|archived_cost|1|—|—|—|
|qcp|—|独立内核检查|archived_cost|1|—|—|—|
|qcp|—|ITP 平均合计|archived_cost|1|—|—|—|
|qcp|—|vc_generation_and_automatic_processing|standalone_qcp|1|0.025516|10472|0|
|qcp|—|coq_compilation_and_assumption_audit|standalone_qcp|2|2.632802|573816|0|
|qcp|—|independent_kernel_check|standalone_qcp|1|294.381366|1808660|0|
|qcp|—|prior_invocations|standalone_qcp|6|51.046165|1805704|0|
|fulminate|—|插桩、编译与首次执行|archived_cost|1|2.459765|44548.0|0|
|fulminate|—|单独运行测试|archived_cost|1|0.081952|1132.0|0|
|fulminate|—|pipeline|supplemental_measured_companion|2|0.311968|45408|0|
|fulminate|—|test|supplemental_measured_companion|2|0.003582|1920|0|
|fulminate|—|pipeline|supplemental_client_boundaries|3|0.324962|45140|0|
|fulminate|—|test|supplemental_client_boundaries|3|0.003898|1920|0|
|tespec|inline|auto_layout|current_contract_recheck|14|0.042220|18428|0|
|tespec|inline|native|current_contract_recheck|14|0.122418|21124|0|
|tespec|inline|auto|current_contract_recheck|0|—|—|0|
|tespec|modular|auto_layout|current_contract_recheck|14|0.041707|18208|0|
|tespec|modular|native|current_contract_recheck|14|0.122116|21120|0|
|tespec|modular|auto|current_contract_recheck|0|—|—|0|
|tespec|inline|auto_layout|unchanged_measurements|0|—|—|—|
|tespec|inline|native|unchanged_measurements|7|0.139915|21120|0|
|tespec|inline|auto|unchanged_measurements|0|—|—|0|
|tespec|modular|auto_layout|unchanged_measurements|0|—|—|—|
|tespec|modular|native|unchanged_measurements|7|0.139699|20920|0|
|tespec|modular|auto|unchanged_measurements|0|—|—|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)
