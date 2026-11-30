# queue_all 结果与成本

本轮将 queue_corrected 翻译的队列谓词改为已有 CNQueueAux，补齐 push_induction 的 front!=next、next!=NULL，类型/字段名与 CN 一致。未加强 CN 规约或复制其无效的不等式假设。

正式68次：34 PASS、34 UNKNOWN。修改源码对应26次：12 PASS、14 UNKNOWN；其中辅助函数8次为2 PASS、6 UNKNOWN。所有预期保持不变，UNKNOWN 不算成功，详见异常回执。

CN 主模块保留原先拒绝/条件性范围；Fulminate兼容层34/34结果按未变CN源和输入复用。QCP已重新生成26个原始VC，完整Goal保留；尚未完成证明、假设审计或独立内核检查。本次模型和ITP均未调用。

入口负控：next=NULL、next=front，在两模式下均旧版SAT且PASS、新版UNSAT且拒绝，8/8符合预期；这些不是新增合法benchmark输入。

|工具/策略|阶段|已测/所需|平均秒|峰值 RSS KiB|token|
|---|---|---:|---:|---:|---:|
|cn |主程序验证|None / None|0.064547|45800.0|0|
|fulminate |locked_original_build|34 / 34|0.129102|46652|0|
|fulminate |compatibility_instrument_compile_first_run|34 / 34|0.478874|47488|0|
|fulminate |compatibility_execution|34 / 34|0.005296|1972|0|
|qcp |native_generation|1 / 1|0.334514|53500|0|
|qcp |agent_proof_filling|0 / None|—|—|—|
|qcp |coq_compilation_and_assumption_audit|0 / None|—|—|—|
|qcp |independent_kernel_check|0 / None|—|—|—|
|tespec inline|auto_layout|34 / 34|6.348012|569264|0|
|tespec inline|native|34 / 34|7.320792|21684|0|
|tespec inline|auto|11 / 11|0.143752|59640|0|
|tespec inline|agent_proof_filling|0 / None|—|—|—|
|tespec inline|coq_compilation_and_assumption_audit|0 / None|—|—|—|
|tespec inline|independent_kernel_check|0 / None|—|—|—|
|tespec modular|auto_layout|34 / 34|6.353930|569160|0|
|tespec modular|native|34 / 34|0.316972|21624|0|
|tespec modular|auto|11 / 11|0.140440|59488|0|
|tespec modular|agent_proof_filling|0 / None|—|—|—|
|tespec modular|coq_compilation_and_assumption_audit|0 / None|—|—|—|
|tespec modular|independent_kernel_check|0 / None|—|—|—|

逐输入时间/RSS/token/原始分支保存在 tespec/current-executions.json。8次超时未返回分支数，保存null，不能当作零。原生部分未知涉及调用绑定或权限阶段，不能由后处理给缺失的调用义务补证。

两轮实际执行、单例依赖诊断、8次入口对照、旧失效证明的已付成本见[修订回执](tespec/contract-revision.json)。预备配置失败曾在发布计量前退出：其RSS/日志保留，部分耗时缺失，不估算、不并入正式性能。正式68次及最终入口对照的已调用阶段时间/RSS完整。

逐行源/输入/报告/Goal/分支及CSV/JSON核对通过。未改源码的42次无PASS退化；修改源码中2个旧PASS现为modular调用权限UNKNOWN，单列于修订回执。旧通用发布校验器仍不支持既有measured矩阵格式，该失败已记录，未冒称全部发布检查通过。
