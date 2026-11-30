# init_array 结果与成本

CN 主程序 VERIFIED；QCP 主程序六个原始义务已证明并完成假设审计、独立内核检查，本次按源/Goal/证书哈希复用。运行库假设见 qcp/current-proof.json。

Fulminate 18/18（CN 与输入未变，复用）；teSpec Auto：inline 18/18 PASS，modular 18/18 PASS。反向数组变体受影响 12 次已重做。测试 ITP 未重跑，不声明双路线完整。

原生、布局和 Auto 分开计量。表中时间为每次阶段调用均值，RSS 为该阶段观测的最大单进程峰值；各次原始测量与分支数见 tespec/current-executions.json。token 均为实际 0，无模型调用。

|工具/策略|阶段|已测/所需|平均秒|峰值 RSS KiB|token|
|---|---|---:|---:|---:|---:|
|cn |主程序验证|None / None|0.315271|44700.0|0|
|fulminate |插桩、编译与首次执行|None / None|2.114022|44480.0|0|
|fulminate |单独运行测试|None / None|0.071001|1132.0|0|
|qcp |native_generation|1 / 1|0.051077|18124|0|
|qcp |proof_authoring|0 / 0|0.000000|—|0|
|qcp |coq_compile_audit|4 / 4|1.884775|579728|0|
|qcp |independent_kernel_check|1 / 1|125.134232|1807556|0|
|qcp |proof_source_preparation|1 / 1|0.022129|9980|0|
|tespec inline|auto_layout|18 / 18|0.044260|18180|0|
|tespec inline|native|18 / 18|0.158984|21304|0|
|tespec inline|auto|11 / 11|0.197375|56864|0|
|tespec inline|agent_proof_filling|0 / None|—|—|—|
|tespec inline|coq_compile_audit|0 / None|—|—|—|
|tespec inline|independent_kernel_check|0 / None|—|—|—|
|tespec modular|auto_layout|18 / 18|0.043243|18132|0|
|tespec modular|native|18 / 18|0.152393|21148|0|
|tespec modular|auto|11 / 11|0.170629|64796|0|
|tespec modular|agent_proof_filling|0 / None|—|—|—|
|tespec modular|coq_compile_audit|0 / None|—|—|—|
|tespec modular|independent_kernel_check|0 / None|—|—|—|

所有修复尝试与额外 Auto 回归的费用单列于 [规约修订回执](tespec/reverse-contract-revision.json)，不重复加到当前执行成本。旧规约对应的 teSpec/QCP 非主程序结果与不再引用的证明文件已删除；CN/Fulminate 测量及共享证明保留。

回归：init_array 36/36，array_load 134/134，read 122/122，singleton 14/14 均符合预期。231 项测试通过（6 项跳过）。
