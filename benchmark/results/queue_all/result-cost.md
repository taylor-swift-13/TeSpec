# queue_all 结果与成本

两种执行模式共 68 次，68 次符合预期。本轮按修改的文件哈希重测 18 次，复用 50 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|34 / 34|PASS 34|
|modular|34 / 34|PASS 34|

主程序 QCP 源码沿用既有验证记录。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|archived_cost|1|0.064547|45800.0|0|
|fulminate|—|locked_original_build|fulminate_compatibility|34|0.129102|46652|0|
|fulminate|—|compatibility_instrument_compile_first_run|fulminate_compatibility|34|0.478874|47488|0|
|fulminate|—|compatibility_execution|fulminate_compatibility|34|0.005296|1972|0|
|qcp|—|native_generation|current_primary_source|1|0.334514|53500|0|
|qcp|—|agent_proof_filling|current_primary_source|0|—|—|—|
|qcp|—|coq_compilation_and_assumption_audit|current_primary_source|0|—|—|—|
|qcp|—|independent_kernel_check|current_primary_source|0|—|—|—|
|tespec|inline|auto_layout|current_contract_recheck|9|5.120975|564300|0|
|tespec|inline|native|current_contract_recheck|9|0.259078|21580|0|
|tespec|inline|auto|current_contract_recheck|5|0.132167|58392|0|
|tespec|modular|auto_layout|current_contract_recheck|9|5.091727|564408|0|
|tespec|modular|native|current_contract_recheck|9|0.252226|21608|0|
|tespec|modular|auto|current_contract_recheck|5|0.125798|58368|0|
|tespec|inline|auto_layout|unchanged_measurements|25|6.037333|564304|0|
|tespec|inline|native|unchanged_measurements|25|0.375042|21828|0|
|tespec|inline|auto|unchanged_measurements|14|0.255403|60036|0|
|tespec|modular|auto_layout|unchanged_measurements|25|6.030986|564292|0|
|tespec|modular|native|unchanged_measurements|25|0.258154|21680|0|
|tespec|modular|auto|unchanged_measurements|14|0.130273|58732|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)
