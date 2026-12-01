# runtime-extras__leaky_main 结果与成本

两种执行模式共 14 次，14 次符合预期。本轮按修改的文件哈希重测 14 次，复用 0 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|7 / 7|FAIL 1、PASS 6|
|modular|7 / 7|FAIL 1、PASS 6|

主程序 QCP 源码已变。上次证明只适用于旧源码。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|archived_cost|1|0.114887|44268.0|0|
|fulminate|—|插桩、编译与首次执行|archived_cost|1|0.904346|44632.0|0|
|fulminate|—|单独运行测试|archived_cost|1|0.028241|1132.0|0|
|fulminate|—|pipeline|supplemental_measured_companion|1|0.323037|44832|0|
|fulminate|—|test|supplemental_measured_companion|1|0.003483|1920|0|
|fulminate|—|pipeline|supplemental_client_boundaries|1|0.324648|44996|0|
|fulminate|—|test|supplemental_client_boundaries|1|0.003813|1920|0|
|tespec|inline|auto_layout|current_contract_recheck|7|0.041951|18180|0|
|tespec|inline|native|current_contract_recheck|7|0.122298|20944|0|
|tespec|inline|auto|current_contract_recheck|1|0.079875|55028|0|
|tespec|modular|auto_layout|current_contract_recheck|7|0.041140|18352|0|
|tespec|modular|native|current_contract_recheck|7|0.122889|21116|0|
|tespec|modular|auto|current_contract_recheck|1|0.084622|54908|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)
