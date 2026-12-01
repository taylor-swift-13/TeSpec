# runtime-extras__double_free 结果与成本

两种执行模式共 28 次，24 次符合预期。本轮按修改的文件哈希重测 28 次，复用 0 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|12 / 14|PASS 12、UNKNOWN 2|
|modular|12 / 14|PASS 12、UNKNOWN 2|

主程序 QCP 源码已变。上次证明只适用于旧源码。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|archived_cost|1|0.114897|44344.0|0|
|fulminate|—|插桩、编译与首次执行|archived_cost|1|1.606816|44472.0|0|
|fulminate|—|单独运行测试|archived_cost|1|0.055451|1404.0|0|
|fulminate|—|pipeline|supplemental_measured_companion|2|0.318325|45052|0|
|fulminate|—|test|supplemental_measured_companion|2|0.003646|1920|0|
|fulminate|—|fault_probe|supplemental_measured_companion|2|—|—|0|
|fulminate|—|pipeline|supplemental_client_boundaries|2|0.307606|45568|0|
|fulminate|—|test|supplemental_client_boundaries|2|0.004031|1920|0|
|tespec|inline|auto_layout|current_contract_recheck|14|0.042254|18180|0|
|tespec|inline|native|current_contract_recheck|14|0.120456|21096|0|
|tespec|inline|auto|current_contract_recheck|0|—|—|0|
|tespec|modular|auto_layout|current_contract_recheck|14|0.041315|18420|0|
|tespec|modular|native|current_contract_recheck|14|0.121534|21128|0|
|tespec|modular|auto|current_contract_recheck|0|—|—|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)
