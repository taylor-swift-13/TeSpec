# 从相同的 C 调用比较 TeSpec 与 Fulminate

[FormalEval 逐输入记录](formaleval.csv) · [分层统计](formaleval.json) · [CN–QCP 逐输入记录](legacy.csv) · [分层统计](legacy.json)

## 怎样读这些结果

每行记录一次调用。先固定源文件、目标函数和输入，再运行两端。`same_code` 要求函数签名、函数体及同一翻译单元中其他辅助函数的 C 词元一致。比较忽略注释、预处理指令和空白，CN–QCP 组还排除测试用的 `main`。这个条件没有证明头文件、ABI 或规约等价。特别是有符号溢出、未初始化读和内存所有权错误，即使两端的程序词元相同，检查内容也可能不同。

- `cn` 使用原始注释，`PASS` 表示目标已插桩、驱动直接调用了目标且进程正常完成。`FAIL` 需要检查器的失败记录。生成 C、编译、链接、信号和异常退出逐类列出。`no_cn` 表示缺少 CN 对应项。
- `control_*` 和 `latest_*` 取两路各自的 Auto 结果，不把 ITP 重放计入自动化率。`paired` 使用原有联合判定规则，要求两路都通过、入口一致、inline 得到完整终态才记 PASS。`UNKNOWN`、`ERROR`、`CRASH` 和 `INVALID` 分列。`joint` 只交叉统计两端都给出 PASS 或 FAIL 的输入，键的顺序为 CN、TeSpec。
- `aligned` 包括有对应关系的所有输入。`same_code_cn_started` 要求代码词元一致且原生 CN 到达运行阶段，保留信号和异常退出。`same_code_cn_decided` 再限制为原生 CN 给出判定的输入。按后一个条件选择的集合天然排除了所有 CN 未完成项。
- `costs` 累加每个任务的实测耗时。CN 为每条输入分别插桩、编译、链接和执行，分项只包含原规约，另行测量的矛盾后置条件没有计入。TeSpec 按目标批量提交，累计双路报告中的 `duration_seconds`，含启用的自动重放，排除 C 驱动捕获。运行时还有其他作业并发，耗时只用于描述这次测量。

旧版 `control` 把绑定内存视作被调方的精确足迹，即默认 `owned`。新版 `latest` 对具体 C 调用打开 `qcp.memory_scope = "caller"`，把同一份捕获结果视为调用者堆。被调方只获前置条件授权的子堆，其余单元留给调用者，返回时按分离逻辑的框架规则合并。两者的实参和入口字节保持一致，许可与终态检查范围发生了变化。各表的 `costs` 记录实际执行器摘要和内存范围。其中 `external_effects` 统计 inline 记录的候选调用效果，`complete_inputs` 另列获得完整终态的输入。旧版没有记录验证方式，用 `not_recorded` 标明。出现候选效果并不保证所有调用义务均已解决。

## FormalEval

[题目和源文件摘要](../../formaleval/sources.jsonl)覆盖 147 道题、367 条输入。两端从相同的题面参数、对象内容、指针关系和容量生成 C 调用。TeSpec 在 wasm32 中运行 `main` 到目标调用处，传给 Auto 的每项只含标识、实参和具体单元。检查脚本验证两个版本的入口摘要、源文件摘要和作业绑定。CN 在宿主机上执行原生 C，使用固定的 [CN 与 Cerberus 构建](../../formaleval/runtime/README.md)。

110 道题、273 个输入有 CN 端，82 道题、209 个输入满足 `same_code`。原生 CN 在 273 个输入中正常完成 80 个。另 149 个编译失败、36 个链接失败、2 个插桩失败、4 个收到信号、2 个异常退出。80 个完成的输入在加入矛盾后置条件后都触发了目标函数中新增的检查。209 个代码匹配的输入中，49 个进入运行阶段，47 个正常完成，2 个异常退出。

`diagnostic` 复用既有的补充实验协议。能够唯一推导整数幽灵参数时显式传入，只在编译失败时重试修复后的生成代码。`diagnostic_variant` 标明选择路径。这个协议有 143 次正常完成且检出对应的矛盾控制，另有 7 次触发失败检查。各路径有重叠，统计时每个输入只选一条。

| 输入 | 数量 | 原生 CN 判定 | 补充 CN 判定 | TeSpec 旧版判定 | TeSpec 新版判定 | 新版 UNKNOWN |
|---|---:|---:|---:|---:|---:|---:|
| 题目配对 | 273 | 80 | 150 | 100 | 201 | 72 |
| C 词元一致 | 209 | 47 | 111 | 59 | 147 | 62 |
| C 词元一致且原生 CN 有判定 | 47 | 47 | 47 | 46 | 46 | 1 |

两组 TeSpec 列均取联合 PASS 或 FAIL。代码一致的 209 个输入中，新版有 166 个完整终态，54/82 题的全部输入都有判定。原生 CN 成功的 47 个输入中双方共同判定的 46 个都通过。209 个输入上，原生 CN 插桩、编译、链接、执行累计耗时 57.05 秒，160 个输入未能完成构建。TeSpec 双路作业从 1,474.85 增至 2,073.27 秒。两边的实际执行量和成本不同。

[链接诊断](links.csv)逐条对照缺失的外部符号和 QCP 实际记录的调用效果。原生 CN 在代码一致的输入中有 25 条链接失败。每条都有至少一个缺失符号出现在同一输入的调用效果中。25 条均取得完整终态，24 条联合通过。补充配置在同一代码范围内剩余 82 条链接失败，73 条有这样的符号交集，60 条完整返回，44 条联合通过。一个声明名相同只能定位操作，不能证明两个规约等价。

### 补充配置的七次分歧

补充 CN 的 7 个失败都触发了后置资源泄漏检查，TeSpec 全部通过。代码匹配时有 95 个共同判定，91 个一致，另 4 个来自两个只读取数组并按原内容归还的目标。原生 CN 在这 7 个输入上都未通过编译。

[独立实验](lifetimes.json)只选取补充配置发生检查失败的输入，核对原始回执和生成单元摘要。修复后的循环初始化器在所有权表中登记了局部变量，生成代码在变量离开作用域时缺少相应的注销。我们给已登记的循环局部变量增加作用域结束时的注销，保留原有泄漏检查、数组条件和返回值断言。7 个输入全部正常完成。加入矛盾后置条件后，7 次都在目标中的新增假断言处失败。实验只解释这组资源检查分歧，原始表中的 7 次失败仍然保留。

## 原有 45 组

[配对](../../cn-qcp/pairs.csv)和[调用计划](../../cn-qcp/cases.csv)按 `pair_id`、`case_id` 对齐。原生 CN 和[注释移植版](../../cn-qcp/replay/README.md)各自重跑所有 1,561 行。经审查的范围含 44 组、93 个目标、1,505 行，对应 1,493 个不同的 QCP 输入。其余 56 行保留来源和 CN 结果。原生 CN 在审查范围内有 266 次通过、106 次检查失败、1,126 次插桩失败和 7 次链接失败。移植版有 1,093 次通过、412 次检查失败，`adapted` 单列。

本轮 QCP 对照预先按原生 CN 是否进入已插桩的目标调用阶段筛选，不使用通过或失败结果。372 行达到运行阶段，其中 282 行符合 `same_code`。`qcp_rows` 是各层实际提交的行数，空白列表示未选入实验。选择原始 QCP 译文，跳过旧的输入专用规约和手写逻辑绑定。`effects_main.py` 从 CN 驱动提取调用前的 C 语句和实参表达式，去掉调用后的清理和参考答案。对于带指针的结构体，按字段次序递归比较标量类型和指针层数，允许标签改名。对 CN 分配原语和有明确非空 `Block` 契约的零参数分配器，在驱动中为每个分配点创建单独的局部对象，保留初始化、别名和指针边。该适配仅用于构造调用者初态。

[全部 1,505 个配对的独立复跑](coverage/README.md)不使用上述运行阶段筛选。TeSpec 给出 1,157 个判定，另有 223 个 UNKNOWN、96 个 ERROR 和 29 个安全故障。移植版在这 1,157 个共同判定上全部一致，并判定了其余各行。代码匹配的 1,033 个配对中，TeSpec 给出 976 个判定，尚余 28 个 UNKNOWN 和 29 个安全故障。以下 372 行的双路判定在全量复跑中逐项复现。

### 372 个原生 CN 已运行的输入

| 执行器 | 路径 | PASS | FAIL | UNKNOWN | CRASH | ERROR |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `2266556e` | inline | 220 | 75 | 42 | 7 | 28 |
|  | modular | 256 | 81 | 0 | 7 | 28 |
|  | 联合 | 220 | 81 | 36 | 7 | 28 |
| `d925ad42` | inline | 220 | 75 | 42 | 23 | 12 |
|  | modular | 256 | 81 | 0 | 23 | 12 |
|  | 联合 | 220 | 81 | 36 | 23 | 12 |
| `557aaa0e` | inline | 263 | 80 | 6 | 23 | 0 |
|  | modular | 263 | 86 | 0 | 23 | 0 |
|  | 联合 | 263 | 86 | 0 | 23 | 0 |

完整终态由 298 个增至 346 个。双路作业累计分别耗时 262.23、268.44、306.85 秒。三次测量均使用一个工作进程，旧版和中间版本在同一主机上的运行时间部分重叠。

严格匹配代码的 282 行里，原生 CN 给出 176 次通过、106 次检查失败。新版 TeSpec 联合判定为 173 次通过、86 次失败、23 次访问或安全故障。双方都给出 PASS 或 FAIL 的 259 行中有 256 行一致。其余 3 行涉及无符号加法回绕，原生 CN 触发后置条件，移植注释把和显式归约到 32 位后与 QCP 同为通过。CN 的 17 行 `check_c_access` 恰好对应 TeSpec 的 17 次缺失读写权限故障。这一层已筛选 CN 原生可以运行的输入，不能据此断言某一端在整个基准上的未决率更低。

### 中间版本的资源匹配

`ablation_*` 保留 `d925ad42` 的单工重跑，沿用旧版默认的 `owned`。与 `2266556e` 相比，16 次 ERROR 转为可定位的访问故障，其中缺少读权限 14 次、缺少写权限 2 次。其余 12 次 ERROR 均因 C 驱动记录连续 6 个单元而被调方只持有 1 个，入口核对拒绝了额外 5 个单元。

筛选 [逐行记录](legacy.csv) 中的 `ablation_paired == UNKNOWN` 可得 36 行。将 `entry_` 与 `qcp_input_id` 拼接即可还原作业内的具体输入名。这 36 行均在调用边界遇到同一问题。调用方持有已初始化单元，外部规约要求同址、同类型的未指定值单元。该中间版本的匹配器要求两边的初始化标记相同。QCP 的 [typed_poly_store_poly_undef_store](../../../runtime/qcip/SeparationLogic/SeparationLogic/StoreAux.v#L751) 允许在保留所有权时忘掉值。[UInt 特例](../../../runtime/qcip/SeparationLogic/SeparationLogic/StoreAux.v#L577) 将它归约到四字节存储。新版在这 36 行都生成了完整调用效果，每次消耗一个已授权单元，既不创建也不返还单元。所有 36 行均通过。前述 12 次入口核对错误在保留调用者帧后得到 7 个通过和 5 个反例。

新版剩余 6 次 inline 未能确定返回值，都来自一次返回局部形参地址的函数在不同输入上的调用。modular 检查发现出口缺少后置条件要求的活单元，6 行均给出 FAIL。

### 对额外安全报告的独立复查

对每条原生 CN 正常完成而 TeSpec 报安全故障的输入，复用 CN 原始 `case.c` 的完整字节。先运行 Clang Static Analyzer，再用同一个 Clang 以 `-O0 -fno-builtin -fsanitize=undefined -fno-sanitize-recover=undefined` 编译和执行。编译器、驱动摘要、独立诊断和退出码见 [safety.csv](safety.csv)。样本按双方结果的差异选择，不能由此估计总体检出率。

6 行对应 4 份不同的 C 驱动。3 个构造输入分别执行 `INT_MAX + 1`、`INT_MIN + (-1)` 和 `-INT_MIN`，UBSan 均报告有符号算术溢出。另外 3 行共享一份来自[原始 CN 示例](../../programs/incr/variants/cn_original_slf0_basic_incr.signed.broken/cn/slf0_basic_incr.signed.broken.c)的驱动。该规约只要求分配了存储，函数却在写入前读取内容。静态分析器从调用者声明未初始化单元追踪到被调方加法中的读取。这项诊断来自静态分析，执行 UBSan 二进制时该输入正常返回。

## 复现

从 TeSpec 根目录执行。准备[运行环境](../../../docs/main-study.md)和 [CN 实验环境](../../formaleval/runtime/README.md)，激活后设置 `FORMAL_EVAL`、`CN_LAB`、`RUNTIME` 和空的输出目录 `WORK`，均使用绝对路径。`BEFORE` 和 `AFTER` 指向两版执行器。`OLD_TREE` 是 TeSpec 提交 `fe5aed148f1d5d7b8d1ae34abad3f7ac7e398a3b` 的单独导出目录，用同一份 `effects_main.py` 启动旧版 Python 后端。

```sh
f="$WORK/fe"
p="$WORK/primary"
rc="$CN_LAB/receipt.json"
b=tools/benchmark
python3 "$b/formaleval_cn.py" "$f/cn" --root "$FORMAL_EVAL" --receipt "$rc" --jobs 2
python3 "$b/formaleval_repair.py" "$f/cn" "$f/repaired" --receipt "$rc" --jobs 2
python3 "$b/formaleval_ghost.py" "$f/cn" "$f/ghost" --root "$FORMAL_EVAL" --receipt "$rc" --jobs 2
python3 "$b/fulminate_replay.py" --receipt "$rc" --output "$p/original" --jobs 2
python3 "$b/fulminate_replay.py" --receipt "$rc" --output "$p/compat" --jobs 2 --compat
python3 "$b/formaleval_main.py" "$WORK/mains" --root "$FORMAL_EVAL" --binary "$BEFORE" --runtime "$RUNTIME"
cp "$b/effects_main.py" "$OLD_TREE/$b/effects_main.py"
for version in control final; do
    if test "$version" = control; then tree="$OLD_TREE"; exe="$BEFORE"; scope=owned
    else tree="$PWD"; exe="$AFTER"; scope=caller; fi
    python3 "$tree/$b/main_study.py" "$WORK/$version" --fe "$WORK/mains/index.json" \
        --binary "$exe" --runtime "$RUNTIME" --workers 3 --without-hints
    python3 "$tree/$b/effects_main.py" "$WORK/legacy-$version" --native-inputs "$p/original/results.jsonl" \
        --binary "$exe" --runtime "$RUNTIME" --jobs 1 --memory-scope "$scope"
done
python3 "$b/effects_comparison.py" "$WORK" "$WORK/tables" --root "$FORMAL_EVAL" --receipt "$rc" \
    --control "$WORK/control" --latest "$WORK/final" \
    --legacy-control "$WORK/legacy-control" --legacy-latest "$WORK/legacy-final"
python3 "$b/effect_links.py" "$WORK/final" "$f" "$WORK/tables"
python3 "$b/effect_lifetimes.py" "$f" "$WORK/tables" "$WORK/lifetimes" "$rc"
python3 "$b/effects_safety.py" "$p/original" "$WORK/tables" "$WORK/safety"
```

如果保留了中间版本的原始重跑目录，可在 `effects_comparison.py` 命令中另加 `--legacy-ablation "$WORK/legacy-ablation"` 核对三组。中间版本还早于部分证明调度调整，耗时差不能单独归因于匹配规则。去掉两次 `effects_main.py` 的 `--native-inputs` 参数，可以独立执行全部审查通过的 QCP 输入。各组使用相同的 64 轮循环展开和 64 层调用预算。
