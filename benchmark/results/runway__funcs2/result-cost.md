# runway__funcs2 结果与成本

两种执行模式共 300 次，240 次符合预期。本轮按修改的文件哈希重测 60 次，复用 240 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|120 / 150|ERROR 30、PASS 120|
|modular|120 / 150|ERROR 30、PASS 120|

主程序 QCP 源码沿用既有验证记录。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|archived_cost|1|0.064621|42764.0|0|
|qcp|—|VC 生成与自动处理|archived_cost|1|7.637545|102096.0|0|
|qcp|—|agent 填写证明|archived_cost|1|—|—|—|
|qcp|—|Coq 编译与假设审计|archived_cost|1|1.108023|550548.0|0|
|qcp|—|独立内核检查|archived_cost|1|—|—|—|
|qcp|—|ITP 平均合计|archived_cost|1|—|—|—|
|qcp|—|vc_generation_and_automatic_processing|standalone_qcp|1|0.004949|3084|0|
|qcp|—|prior_invocations|standalone_qcp|1|0.003576|1920|0|
|fulminate|—|插桩、编译与首次执行|archived_cost|1|6.323749|45680.0|0|
|fulminate|—|单独运行测试|archived_cost|1|—|—|0|
|fulminate|—|locked_original_build|fulminate_compatibility|150|0.092090|44340|0|
|fulminate|—|compatibility_instrument_compile_first_run|fulminate_compatibility|150|0.695352|47776|0|
|fulminate|—|compatibility_execution|fulminate_compatibility|150|0.007483|1968|0|
|fulminate|—|prior_compatibility_build|fulminate_compatibility|150|0.610103|47832|0|
|fulminate|—|prior_compatibility_test|fulminate_compatibility|150|0.006555|1972|0|
|tespec|inline|auto_layout|current_contract_recheck|30|0.043994|18160|0|
|tespec|inline|native|current_contract_recheck|30|0.142310|21140|0|
|tespec|inline|auto|current_contract_recheck|0|—|—|0|
|tespec|modular|auto_layout|current_contract_recheck|30|0.043758|18160|0|
|tespec|modular|native|current_contract_recheck|30|0.141357|21148|0|
|tespec|modular|auto|current_contract_recheck|0|—|—|0|
|tespec|inline|auto_layout|unchanged_measurements|0|—|—|—|
|tespec|inline|native|unchanged_measurements|120|0.228194|35556|0|
|tespec|inline|auto|unchanged_measurements|0|—|—|0|
|tespec|modular|auto_layout|unchanged_measurements|0|—|—|—|
|tespec|modular|native|unchanged_measurements|120|0.701844|22224|0|
|tespec|modular|auto|unchanged_measurements|0|—|—|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)

40 个函数配对的纯前条件和后条件共核对 80 次。对 38 个去重后的 SMT 差异查询，Z3 全部返回 UNSAT。两种模式各有 30 次在生成 VC 前触发 QCP 分支上限。[可重放的规约查询](evidence/contract-projection.smt2)
