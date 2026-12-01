# init_array 结果与成本

两种执行模式共 36 次，36 次符合预期。本轮按修改的文件哈希重测 12 次，复用 24 次。测试 ITP 暂缓。

|模式|符合预期 / 总数|实际结果|
|---|---:|---|
|inline|18 / 18|PASS 18|
|modular|18 / 18|PASS 18|

主程序 QCP 源码沿用既有验证记录。 CN 与 Fulminate 沿用各自原有测量范围。

|工具|模式|阶段|测量范围|次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|unchanged_cn_source_receipt|1|0.315271|44700.0|0|
|fulminate|—|插桩、编译与首次执行|unchanged_cn_source_receipt|1|2.114022|44480.0|0|
|fulminate|—|单独运行测试|unchanged_cn_source_receipt|1|0.071001|1132.0|0|
|qcp|—|native_generation|unchanged_primary_proof_hash_reuse|1|0.051077|18124|0|
|qcp|—|proof_authoring|unchanged_primary_proof_hash_reuse|0|—|—|0|
|qcp|—|coq_compile_audit|unchanged_primary_proof_hash_reuse|4|1.884775|579728|0|
|qcp|—|independent_kernel_check|unchanged_primary_proof_hash_reuse|1|125.134232|1807556|0|
|qcp|—|proof_source_preparation|unchanged_primary_proof_hash_reuse|1|0.022129|9980|0|
|tespec|inline|auto_layout|current_contract_recheck|6|0.042264|17984|0|
|tespec|inline|native|current_contract_recheck|6|0.141332|21064|0|
|tespec|inline|auto|current_contract_recheck|6|0.245370|56860|0|
|tespec|modular|auto_layout|current_contract_recheck|6|0.043176|18104|0|
|tespec|modular|native|current_contract_recheck|6|0.131037|21116|0|
|tespec|modular|auto|current_contract_recheck|6|0.237951|64336|0|
|tespec|inline|auto_layout|unchanged_measurements|12|0.044937|18204|0|
|tespec|inline|native|unchanged_measurements|12|0.166879|21304|0|
|tespec|inline|auto|unchanged_measurements|5|0.145951|56172|0|
|tespec|modular|auto_layout|unchanged_measurements|12|0.046252|17984|0|
|tespec|modular|native|unchanged_measurements|12|0.166517|21100|0|
|tespec|modular|auto|unchanged_measurements|5|0.085215|55480|0|

[逐例实测与分支](tespec/current-executions.json) · [源码修订与重测范围](tespec/cn-alignment-recheck.json)
