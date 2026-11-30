# queue_all 结果与成本

34 个用例分别运行 inline 和 modular，Auto 共 68 PASS。原有 34 次 PASS 全部保留。原 34 次 UNKNOWN 中，22 次使用相同输入通过，12 次使用与 CN 驱动分配拓扑一致的堆夹具通过。12 次旧绑定另行实跑仍为 UNKNOWN。

CN 和 Fulminate 复用原始测量。QCP 主程序已生成 26 个原始 VC，完整证明仍待完成。测试 ITP 延期。

|工具|模式|阶段|已测次数|平均秒|最大进程 RSS（KiB）|token|
|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|1|0.064547|45800.0|0|
|fulminate|—|locked_original_build|34|0.129102|46652|0|
|fulminate|—|compatibility_instrument_compile_first_run|34|0.478874|47488|0|
|fulminate|—|compatibility_execution|34|0.005296|1972|0|
|qcp|—|native_generation|1|0.334514|53500|0|
|qcp|—|agent_proof_filling|0|—|—|—|
|qcp|—|coq_compilation_and_assumption_audit|0|—|—|—|
|qcp|—|independent_kernel_check|0|—|—|—|
|tespec|inline|auto_layout|34|7.608332|569292|0|
|tespec|inline|native|34|0.350270|21828|0|
|tespec|inline|auto|20|0.236332|60036|0|
|tespec|inline|agent_proof_filling|0|—|—|—|
|tespec|inline|coq_compilation_and_assumption_audit|0|—|—|—|
|tespec|inline|independent_kernel_check|0|—|—|—|
|tespec|modular|auto_layout|34|7.613373|569336|0|
|tespec|modular|native|34|0.269428|21680|0|
|tespec|modular|auto|20|0.148881|59600|0|
|tespec|modular|agent_proof_filling|0|—|—|—|
|tespec|modular|coq_compilation_and_assumption_audit|0|—|—|—|
|tespec|modular|independent_kernel_check|0|—|—|—|
|tespec|共享输入准备|fixture_coq_compilation|4|1.239072|565728|0|
|tespec|共享输入准备|fixture_assumption_audit|1|1.424105|576220|0|
|tespec|共享输入准备|fixture_independent_kernel_check|1|0.815107|244364|0|

每次执行的分支、源文件和原始 VC 哈希见[逐例记录](tespec/current-executions.json)。夹具引理的编译、假设与内核检查和回归成本见[修复回执](tespec/finite-segment-repair.json)。正式时间在共享主机并发负载下测得。
