# runtime-extras__up_malloc_down_free 结果与成本

两种执行模式共 28 次，28 次符合预期。本轮按修改的文件哈希重测 14 次，复用 14 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|14 / 14|PASS 14|
|modular|14 / 14|PASS 14|

主程序 QCP 源码已变。上次证明只适用于旧源码。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|archived_cost|1|0.114808|44672.0|0|
|fulminate|—|插桩、编译与首次执行|archived_cost|1|1.657332|44560.0|0|
|fulminate|—|单独运行测试|archived_cost|1|0.055874|1132.0|0|
|fulminate|—|pipeline|supplemental_measured_companion|1|0.318226|45088|0|
|fulminate|—|test|supplemental_measured_companion|1|0.003073|1920|0|
|fulminate|—|pipeline|supplemental_client_boundaries|2|0.325114|45412|0|
|fulminate|—|test|supplemental_client_boundaries|2|0.003835|1920|0|
|tespec|inline|auto_layout|current_contract_recheck|7|0.043371|18248|0|
|tespec|inline|native|current_contract_recheck|7|0.122749|21076|0|
|tespec|inline|auto|current_contract_recheck|0|—|—|0|
|tespec|modular|auto_layout|current_contract_recheck|7|0.041572|18000|0|
|tespec|modular|native|current_contract_recheck|7|0.122591|21116|0|
|tespec|modular|auto|current_contract_recheck|0|—|—|0|
|tespec|inline|auto_layout|unchanged_measurements|0|—|—|—|
|tespec|inline|native|unchanged_measurements|7|0.152081|21088|0|
|tespec|inline|auto|unchanged_measurements|0|—|—|0|
|tespec|modular|auto_layout|unchanged_measurements|0|—|—|—|
|tespec|modular|native|unchanged_measurements|7|0.150976|21096|0|
|tespec|modular|auto|unchanged_measurements|0|—|—|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)
