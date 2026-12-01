# abs 结果与成本

两种执行模式共 114 次，114 次符合预期。本轮按修改的文件哈希重测 16 次，复用 98 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|57 / 57|CRASH 1、FAIL 18、PASS 38|
|modular|57 / 57|CRASH 1、FAIL 18、PASS 38|

主程序 QCP 源码沿用既有验证记录。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|archived_cost|1|0.083727|43728.0|0|
|qcp|—|VC 生成与自动处理|archived_cost|1|0.009015|4976.0|0|
|qcp|—|agent 填写证明|archived_cost|1|63.844000|299408.0|83572|
|qcp|—|Coq 编译与假设审计|archived_cost|1|4.225749|579576.0|0|
|qcp|—|独立内核检查|archived_cost|1|131.849567|2043756.0|0|
|qcp|—|ITP 平均合计|archived_cost|1|199.919316|2043756.0|83572|
|fulminate|—|插桩、编译与首次执行|archived_cost|1|6.542841|44300.0|0|
|fulminate|—|单独运行测试|archived_cost|1|0.226763|1400.0|0|
|tespec|inline|auto_layout|current_contract_recheck|8|0.043299|18148|0|
|tespec|inline|native|current_contract_recheck|8|0.121610|21100|0|
|tespec|inline|auto|current_contract_recheck|0|—|—|0|
|tespec|modular|auto_layout|current_contract_recheck|8|0.042046|18148|0|
|tespec|modular|native|current_contract_recheck|8|0.120936|21172|0|
|tespec|modular|auto|current_contract_recheck|0|—|—|0|
|tespec|inline|auto_layout|unchanged_measurements|0|—|—|—|
|tespec|inline|native|unchanged_measurements|49|0.123448|21132|0|
|tespec|inline|auto|unchanged_measurements|0|—|—|0|
|tespec|modular|auto_layout|unchanged_measurements|0|—|—|—|
|tespec|modular|native|unchanged_measurements|49|0.122547|21160|0|
|tespec|modular|auto|unchanged_measurements|0|—|—|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)
