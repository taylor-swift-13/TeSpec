# init_array 结果与成本

CN 主程序 VERIFIED；QCP 主程序六个原始义务的证明、假设审计、独立内核证书按哈希复用，运行库假设见 qcp/current-proof.json。

Fulminate 18/18（CN 与输入未变，复用）。teSpec Auto：inline 18/18 PASS、modular 18/18 PASS。本次初始化数组变体六个输入、两种策略共12次实际重跑；其余24次身份核对后复用。测试 ITP 未重跑，不声明双路线完整。

以下时间为每次阶段调用均值，RSS 是阶段内最大单进程峰值；逐输入时间/RSS/token/分支保存于 tespec/current-executions.json。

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
|tespec inline|auto_layout|18 / 18|0.045725|18204|0|
|tespec inline|native|18 / 18|0.183160|21304|0|
|tespec inline|auto|11 / 11|0.197375|56864|0|
|tespec inline|agent_proof_filling|0 / None|—|—|—|
|tespec inline|coq_compile_audit|0 / None|—|—|—|
|tespec inline|independent_kernel_check|0 / None|—|—|—|
|tespec modular|auto_layout|18 / 18|0.045348|18132|0|
|tespec modular|native|18 / 18|0.178626|21148|0|
|tespec modular|auto|11 / 11|0.170629|64796|0|
|tespec modular|agent_proof_filling|0 / None|—|—|—|
|tespec modular|coq_compile_audit|0 / None|—|—|—|
|tespec modular|independent_kernel_check|0 / None|—|—|—|

首次漏写循环变量的12次实际执行（7 PASS、5 ERROR）及最终12次执行的费用分别记录于[初始化数组修订回执](tespec/initialized-contract-revision.json)，不把失败成本藏入最终性能均值。输出目录误复用被源哈希检查拒绝，未采纳旧结果。本次没有模型、ITP 或执行器修改。

前序反向数组修订与通用 Auto 规则的费用仍按[原修订范围](tespec/reverse-contract-revision.json)保留，旧初始化数组结果已从该回执及活动记录移除。

受影响12次最终均由原生阶段 PASS，无残余义务，Auto/ITP 均跳过。现行逐行绑定与费用审计通过；旧通用发布校验器不支持既有 measured-executions 格式，该兼容性缺口单独记录，未宣称旧校验器通过。
