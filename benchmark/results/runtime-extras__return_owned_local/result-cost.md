# runtime-extras__return_owned_local 结果与成本

两种执行模式共 26 次，26 次符合预期。本轮按修改的文件哈希重测 26 次，复用 0 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|13 / 13|FAIL 7、PASS 6|
|modular|13 / 13|FAIL 7、PASS 6|

主程序 QCP 源码已变。上次证明只适用于旧源码。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|archived_cost|1|0.165375|43244.0|0|
|fulminate|—|插桩、编译与首次执行|archived_cost|1|1.542340|44512.0|0|
|fulminate|—|单独运行测试|archived_cost|1|0.051817|1412.0|0|
|fulminate|—|pipeline|supplemental_measured_companion|1|0.335024|45224|0|
|fulminate|—|test|supplemental_measured_companion|1|0.003723|1920|0|
|fulminate|—|pipeline|supplemental_client_boundaries|1|0.324894|45684|0|
|fulminate|—|test|supplemental_client_boundaries|1|0.003540|1920|0|
|tespec|inline|auto_layout|current_contract_recheck|13|0.042288|18232|0|
|tespec|inline|native|current_contract_recheck|13|0.120506|21080|0|
|tespec|inline|auto|current_contract_recheck|7|0.093743|55428|0|
|tespec|modular|auto_layout|current_contract_recheck|13|0.042541|18192|0|
|tespec|modular|native|current_contract_recheck|13|0.124037|21132|0|
|tespec|modular|auto|current_contract_recheck|7|0.094788|55456|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)
