# CN–QCP 全部审查通过的调用

[逐输入结果](legacy.csv) · [统计、交叉表和安全诊断](legacy.json) · [配对来源](../../../cn-qcp/pairs.csv) · [预先确定的调用](../../../cn-qcp/cases.csv)

TeSpec 在 1,505 行中自动给出 1,157 个 PASS 或 FAIL，占 76.88%。原生 Fulminate 给出 372 个，占 24.72%，其余调用停在插桩或链接阶段。[移植注释后](../../../cn-qcp/replay/README.md)，Fulminate 给出 1,505 个判定。**按是否得到 PASS 或 FAIL 衡量，TeSpec 超过原生版本，低于移植版。** 插桩和链接失败属于运行前的工具链问题，单独统计。三组数据没有建立两端语义 UNKNOWN 率的高低关系。

## 分母与运行方法

[45 组计划](../../../cn-qcp/README.md)有 1,561 行。取预先标记为 `source_reviewed` 的 44 组、93 个目标、1,505 行。目标用程序组和 CN 函数名标识。其余 56 行中，30 行缺少显式 CN 规约，21 行只有调用者断言，3 行输出块无法对齐，2 行受 32 位布局限制。两种 CN 配置均已重跑全部 1,561 行，此处复用[本轮对照](../README.md)的原始回执，只汇总上述 1,505 行。

QCP 端在读取 CN 运行结果前按完整调用计划生成 C `main`，复用调用前的 C 初始化、实参和指针关系，使用原始 QCP 译文。12 个 `qcp_input_id` 各对应两行，按相同输入只执行一次，再按 `(pair_id, case_id)` 展开统计。258 批共 1,493 份驱动全部在 wasm32 中捕获成功，拒绝 0，捕获出错 0，批作业失败 0。去重后的联合结果为 755 PASS、390 FAIL、223 UNKNOWN、96 ERROR、29 CRASH。与[单独提交的 372 行](../legacy.csv)相比，全部 372 行的主函数摘要、入口摘要、两路判定及联合判定均一致。

执行器取 sac `557aaa0e`，`memory_scope=caller`。对同一份实参和完整调用者堆同时启动 inline、modular，只计各路 Auto 原始结果。未提供逻辑绑定或指定答案。inline 沿实际路径逐轮检查不变式，modular 检查归纳义务和断言。联合 PASS 要求两路都通过、入口一致且取得完整终态。任一路有确定的 FAIL 时，另一条路径的 UNKNOWN 不会掩盖反例。有 1,158 行取得完整终态，另有 8 行由 modular 单独确定失败。

## 同一分母上的结果

| 配置 | PASS | FAIL | UNKNOWN | ERROR | CRASH | 插桩失败 | 编译失败 | 链接失败 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 原生 Fulminate | 266 | 106 | — | — | — | 1,126 | 0 | 7 |
| 移植注释的 Fulminate | 1,093 | 412 | — | — | — | 0 | 0 | 0 |
| TeSpec inline | 767 | 382 | 231 | 96 | 29 | — | — | — |
| TeSpec modular | 792 | 390 | 198 | 96 | 29 | — | — | — |
| TeSpec 联合 | 767 | 390 | 223 | 96 | 29 | — | — | — |

表中横线指该端没有使用这一分类。TeSpec 的 CRASH 指检查器定位的安全或访问故障。把一个目标的全部输入都判成 PASS 或 FAIL，原生 Fulminate 做到 17/93，移植版 93/93，TeSpec 联合 46/93。原生 Fulminate 未给出判定的 1,133 行中，TeSpec 给出 504 PASS、304 FAIL、223 UNKNOWN、96 ERROR、6 CRASH。

| 输入范围 | 行数 | 原生 CN 判定 | 移植 CN 判定 | 联合判定 | 联合 UNKNOWN | 联合 ERROR | 联合 CRASH |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 来自上游 CN 示例 | 940 | 256 | 940 | 618 | 223 | 96 | 3 |
| 构造的配对变体 | 565 | 116 | 565 | 539 | 0 | 0 | 26 |
| C 代码匹配 | 1,033 | 282 | 1,033 | 976 | 28 | 0 | 29 |
| 上游示例中 C 代码匹配 | 468 | 166 | 468 | 437 | 28 | 0 | 3 |

后两行与前两行有交集。`same_code` 要求签名、函数体和同一翻译单元中其他辅助函数的 C 词元相同，忽略注释、预处理指令、空白和驱动 `main`。这项检查不涉及规约等价性、头文件或 ABI。代码匹配时，TeSpec 联合判定覆盖 94.48%，其余 28 个 UNKNOWN 来自 14 次入口检查和 14 次外部调用，另有 29 次安全故障。

## 入口和外部调用

- 223 个联合 UNKNOWN 中有 198 个停在入口。152 个自动提出的逻辑绑定不满足前置条件，另外 46 个入口未能判定。候选绑定被拒绝并不能排除同一具体输入下存在其他合法绑定。
- 其中一个来源组的 150 行均按值传入六字段结构体。`planned_cells` 为 6，`bound_sources` 为 0。141 行的绑定被拒绝，其余 9 行的观测值与调用不符，记 ERROR。例如 `a21fc6390ea1a834` 的六个字段均为 0，后端却为相应逻辑变量提出 1 至 6。此处需要把按值传入的字段直接关联到前置条件中的投影。
- 另有 25 个联合 UNKNOWN 已满足前置条件，包括 14 次外部调用效果仍为符号形式、7 次调用规约绑定未决、4 次返回值未确定。去重后有 179 个输入记录了 198 个外部调用效果，162 个输入取得完整终态。
- 96 个 ERROR 中，12 个在检查生成的等式时出现整数和整数列表的类型冲突，84 个观测入口与固定输入不符。对后者另行核对两路内存图，66 个保持实参地址不变，重命名内部对象即可对齐全部字段、标量和指针边，9 个单元数量已经不同，9 个有字段值差异。`entry_diagnostic` 只解释差异，结果仍保留 ERROR。

## 交叉复查

原生 Fulminate 与 TeSpec 同时给出 PASS 或 FAIL 的 349 行中，346 行一致。另 3 行的无符号加法在原生版本触发后置条件检查，移植版显式加入 32 位归约后与 TeSpec 一致。移植版与 TeSpec 都给出 PASS 或 FAIL 的 1,157 行全部一致。其余 348 行中，移植版在 223 个 UNKNOWN、96 个 ERROR 和 7 个 CRASH 上通过，在 22 个 CRASH 上触发检查失败。

对移植版通过而 TeSpec 报安全故障的全部 7 行，取移植版插桩前的 `case.c`，用相同 Clang 做静态分析并用 UBSan 独立执行。这些行对应 5 份不同驱动。4 行触发有符号算术溢出诊断，包括原生 CN 未能插桩的 `72798b397cd40315`，该调用对 `INT_MIN` 取负。另 3 行共享一份驱动，静态分析报告读取未初始化值，UBSan 二进制正常返回。`adapted_safety` 保留逐行摘要与诊断。此复查按两端差异选取，不能推算总体检出率。

## 时间和复现

两个低优先级工作进程从准备驱动到完成双路检查共用 950.84 秒。按批累加双路作业用时 1,746.32 秒，包含已启用的自动重放，排除驱动捕获。原生和移植版 Fulminate 按输入累加插桩、编译、链接和执行时间分别为 310.36、991.37 秒。并发负载、提交粒度和完成阶段不同，这些用时不能直接换算成加速比。

从 TeSpec 根目录执行，环境和变量见[主对照复现说明](../README.md)。如果已经保留 `$WORK/primary` 的两组回执，可跳过前两条 Python 命令。QCP 不传 `--native-inputs`，循环和调用深度上限均为 64。汇总脚本核对所有调用计划、捕获内容、源文件、工具链和原始报告，拒绝按原生 CN 运行阶段筛选的作业。

```sh
b=tools/benchmark
python3 "$b/fulminate_replay.py" --receipt "$CN_LAB/receipt.json" --output "$WORK/primary/original" --jobs 2
python3 "$b/fulminate_replay.py" --receipt "$CN_LAB/receipt.json" --output "$WORK/primary/compat" --jobs 2 --compat
nice -n 10 python3 "$b/effects_main.py" "$WORK/coverage" \
    --binary "$AFTER" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_coverage.py" "$WORK/primary" "$WORK/coverage" \
    "$WORK/tables/coverage" --safety "$WORK/coverage-safety"
```
