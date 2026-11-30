# slf_sized_stack 结果与成本

47 个输入在 inline 和 modular 下各 47 PASS。两份 QCP 文件均有修改，按当前源码重新执行了全部 94 次 Auto 测试。sizeOf 和 top 直接覆盖 32 次。本轮测试 ITP 暂缓。

QCP 主程序的 30 个原始目标全部通过 Coq 编译、假设审计和递归内核检查。复用的 CN 原模块验证结果为拒绝，Fulminate 兼容配置为 47/47。

|工具|模式|阶段|调用次数|平均秒|峰值 RSS（KiB）|token|
|---|---|---|---:|---:|---:|---:|
|cn|—|主程序验证|1|0.064575|44868|0|
|fulminate|—|locked_original_build|47|0.104578|46300|0|
|fulminate|—|compatibility_instrument_compile_first_run|47|0.632547|46884|0|
|fulminate|—|compatibility_execution|47|0.007619|1920|0|
|fulminate|—|prior_compatibility_build|47|0.431427|46860|0|
|fulminate|—|prior_compatibility_test|47|0.005457|1972|0|
|qcp|—|native_generation|1|0.293544|42412|0|
|qcp|—|agent_proof_filling|0|—|—|—|
|qcp|—|coq_compilation_and_assumption_audit|3|3.428628|619676|0|
|qcp|—|independent_kernel_check|1|135.483893|2033504|0|
|tespec|inline|auto_layout|47|10.465933|569484|0|
|tespec|inline|native|47|0.182690|21700|0|
|tespec|inline|auto|44|0.118686|57284|0|
|tespec|inline|agent_proof_filling|0|—|—|—|
|tespec|inline|coq_compilation_and_assumption_audit|0|—|—|—|
|tespec|inline|independent_kernel_check|0|—|—|—|
|tespec|modular|auto_layout|47|10.357977|569472|0|
|tespec|modular|native|47|0.175975|21624|0|
|tespec|modular|auto|44|0.117454|57580|0|
|tespec|modular|agent_proof_filling|0|—|—|—|
|tespec|modular|coq_compilation_and_assumption_audit|0|—|—|—|
|tespec|modular|independent_kernel_check|0|—|—|—|

每阶段独立计时，RSS 取该阶段实测最大进程峰值。分支计数见[逐例记录](tespec/current-executions.json)，规约对应与范围见[修订回执](tespec/contract-revision.json)。
