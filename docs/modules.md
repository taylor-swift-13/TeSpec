# 从 C 调用到原始 VC 的自动判定

[论文](../paper/popl.pdf) · [主表](../paper/evidence/modules.json) · [QCP 398](../regression/qcp-398/modules.csv) · [FormalEval 147 题](../benchmark/formaleval/modules.csv) · [上轮](relations.md)

**固定输入下，联合判定从 602/765 增到 608/765，覆盖率从 78.7% 增到 79.5%。** 601 次通过，7 次失败，157 次 UNKNOWN。新增 6 次通过，无判定回退，未确认新的规约失败。FormalEval 全部示例都有判定的题目从 109 增至 111 题。QCP 的双路判定逐条与上轮相同。

## 哪些输入得到了判定

398 条 QCP 规约各一个输入，其中 394 个使用 C `main`，保留原有的 6 个外部函数体。FormalEval 的 147 题共 367 次 C 调用。合计 761 次 C 入口捕获全部成功，作业错误为零，联合判定 608/761，仍有 153 次未决。两路共用同一次捕获，不提供归档的逻辑值与类型提示。

另 4 条 QCP 规约 1035、1049、1050、1077 只有数值函数指针，缺少可调用符号。仅沿用数值实参，未恢复 C 驱动或原逻辑绑定。四条均计入未决，其中 1050 的 modular 没有运行。没有为它们虚构回调。

各列按通过 / 失败 / 未决排列，modular 另有一条未运行。外部调用子集来自 FormalEval，按最初运行中被外部声明阻断的输入预先固定。联合通过要求两路入口一致、inline 具体退出且两路通过。经核实的单路反例可以决定联合失败。

| 输入与版本 | 完整退出 | inline | modular | 联合 |
| --- | ---: | ---: | ---: | ---: |
| QCP 398，初版 | 347 | 298 / 6 / 94 | 312 / 5 / 80 | 284 / 7 / 107 |
| QCP 398，上轮与本轮 | 360 | 329 / 6 / 63 | 320 / 5 / 72 | 304 / 7 / 87 |
| FormalEval 367，初版 | 128 | 127 / 0 / 240 | 245 / 0 / 122 | 126 / 0 / 241 |
| FormalEval 367，上轮 | 318 | 308 / 0 / 59 | 292 / 0 / 75 | 291 / 0 / 76 |
| FormalEval 367，本轮 | 323 | 312 / 0 / 55 | 298 / 0 / 69 | 297 / 0 / 70 |
| 外部调用 169，初版 | 0 | 0 / 0 / 169 | 117 / 0 / 52 | 0 / 0 / 169 |
| 外部调用 169，上轮 | 169 | 159 / 0 / 10 | 147 / 0 / 22 | 146 / 0 / 23 |
| 外部调用 169，本轮 | 169 | 159 / 0 / 10 | 149 / 0 / 20 | 148 / 0 / 21 |

原有的 678 次完整执行返回值和终态均一致。[新增的 5 次执行](../paper/evidence/modules-entries.json)都沿用上轮已通过核验的入口，特化源码、Rocq 入口目标、证明根和证明程序摘要相同。4 次原先在嵌套调用处无法绑定，修复后两路通过。另 1 次原先在入口证明之后超时，本轮到达返回点，仍有 57 条证明查询。其余 2 次新增联合通过来自原本已有具体退出、现已补齐 modular 证明的输入。

## 169 个外部调用输入

全部 169 次执行都有合法出口。共 435 次动态外部调用，其中 322 次直接核验，43 次借用原资源，3 次另证入口，45 次单独核验后置条件，22 次同时核验输入资源和结果。没有遗留未证的候选条件。[候选扰动对照](../paper/evidence/modules-words.json)的 6 个输入原有 11 轮、19 个列表候选和 34 个已核验的后置守卫。每个输入改动一次候选中的一个整数，6 次都实际尝试了改动值，均未获准确认退出。

剩下 21 次联合未决中，11 次仅 inline 通过，1 次仅 modular 通过，9 次两路均未通过。20 个 modular 未决里，16 个已经证明入口，随后在执行阶段超时。另 4 个有 347 条未决查询，其中 338 条集中在两个输入。10 个 inline 未决共有 22 条查询。继续增加外部结果候选，无法解决这些已经选定合法结果的客户端证明。

## 哪些地方可以自动化

### 外部声明给出一次合法的状态变化

[C 驱动](../examples/nested-calls/main.c)运行到目标调用，捕获实参、对象布局、地址、初值和未初始化状态。两路都由 QCP 从这个入口检查，Rocq 可以在 Auto 内核验生成的证明。主表没有加入 ITP 补证。具体返回和终态只属于 inline 实际走过的路径。modular 检查被调方规约允许的结果，单独处理 assertion 与循环不变式的归纳条件。inline 逐轮检查到达的循环头，包括被调函数内部，不用不变式改写当前状态。

1. 使用 QCP 给出的调用见证，固定调用前的逻辑值和调用者保留的堆。根据类型和地址读取资源，优先匹配已有观察的单元。每份资源只能交出一次。交出之后必须正好剩下调用者的帧。
2. 从声明中的等式、区间和资源条件提出返回值与终态。对用计算值代替的逻辑表达式，在原始上下文核验每个替换等式。只给出一个非空指针的数值，不能凭此取得指针指向的内存。
3. 调用前条件、候选结果的合法性、客户端的检查分别记账。只有候选合法，后续执行才有证据。若客户端报错但路径里尚有未证的候选，该错误也不能算作反例。规则与搜索上限见[外部调用](auto.md#只有声明的外部调用)。

[递归示例](../examples/nested-calls/client.c)展示了按调用帧绑定的必要性。入口是 `(3,8)`，递归调用同时赋值 `a=b, b=a`，下一层再传给外部声明。右侧名称都在发起这一次调用的帧中解析。结果是 `8-3=5`。若内层声明缺少所需绑定，即使祖先帧里刚好有同名变量，也保留未决。用例覆盖交换实参、同名遮蔽、选择另一条规约和错误前提，见[回归测试](../tests/test_call_scope.py)。

### 只证明后续检查需要的性质

若后续只检查返回值是否为零，可以直接证明所有合法结果对这个问题给出同一个答案。若要选具体路径，还需给出至少一个合法结果。两个调用即使实参一样，排除分支时也要在各自的前提下证明关系和分支条件约束的是同一个结果。每个原始 VC 有多少个证明根就核对多少个，不能用其中一个代替整条 VC。

[量词覆盖定理](../paper/theory/GuardReflection.v)处理的条件是存在一个满足前提的位置 `i`，使它所要求的每个 `j` 都满足关系。要对任意可判定关系保持答案，外层搜索必须覆盖全部合法 `i`，内层搜索必须为每个合法 `i` 覆盖所需的 `j`。漏掉外层位置可能错过见证，漏掉内层位置可能漏掉反例。否定这种条件时，对每个符合前提的 `i` 都要找到反例。

对一个固定公式，可以用公式本身证明更紧的界。例如 `0 ≤ i ∧ i + m ≤ n` 可以提出半开区间 `[0,n-m+1)`，先证明蕴含，再归约。当前过程限制每层区间至多 128 个点，并要求内层宽度检查在外层下标仍是变量时可归约。不满足限制就保留原始义务。形式证明从解析后的逻辑关系出发，C 语义、内存布局和 VC 生成由 QCP 提供。

### 复用声明与证明依赖

[共享声明](../spectest/goal_module.py)只用于多组正向证明。设原目标有 `s` 字节、分成 `g` 组，若 `(g-1)s ≥ 256 KiB`，就尝试完整编译一次原始目标模块。后续证明使用限定名，逐处核对 Rocq 实际解析到的定义和证明的假设。加载路径、编译器、环境、源码或依赖闭包变更都会使缓存失效。无法确认接口时走单文件检查。不同查询始终要给出各自的证明。

主实验中每组预算 20 秒。共享准备必须在第一组原时限内完成。成功后把准备时间等分给各组，包括依赖检查和加载开销。总预算保持 `20g` 秒，战术搜索不能借用另一组的剩余时间。因而消融实验同时衡量共享声明与准备时间分摊。来自不同作业的语法和编译依赖复用另做对照。

[共享声明消融](../paper/evidence/modules-sharing.json)以[上轮结果](relations.md)为准，选出有多组未决查询且达到共享门槛的全部 7 路，涉及 504 条查询。每路都从空依赖缓存开始，按关、开、开、关重复。在约 3.29 MB 的原始声明上，关闭共享时两轮分别证明 0 和 32 条，开启后两次都证明全部 64 条，耗时 35.39 和 35.06 秒，总预算各为 40 秒。这条输入在全量复跑中也实现了双路通过。其余六路的 440 条查询两种设置都没能证明，其中 385 条集中在两个输入。七路累计耗时均值从 265.15 秒变到 264.33 秒。大文件首次加载、剩余证明和超时成本仍然存在。

[跨作业复用](../paper/evidence/modules-reuse.json)和[抽样复用](../paper/evidence/modules-sample.json)同样按关、开、开、关运行。各轮使用新进程、单 worker，证明预算统一设为每组 60 秒。核对 C 驱动、入口、执行结果、每条 VC 的判定和包含证明脚本及退出状态的编译记录。

| 固定工作量 | 定义、库和命名空间编译 | 原始证明尝试 | 耗时中位数 | CPU 时间中位数 |
| --- | ---: | ---: | ---: | ---: |
| 5 次调用 | 96 → 6 | 33 → 33 | 73.34 → 36.73 秒 | 84.73 → 41.19 秒 |
| 按作业摘要选出的 11 次调用 | 418 → 31 | 58 → 58 | 243.52 → 82.89 秒 | 410.93 → 110.94 秒 |

11 次调用的[第一组记录](../paper/evidence/modules-sample-initial.json)中，第一轮有 3 次编译未取得退出码，另三轮明确拒绝同样的证明。四轮的脚本和最终判定相同。整组按相同条件重新运行后，全部编译结果一致。表中只计入完整复测的四轮。这里的 49.9% 和 66.0% 降幅衡量固定工作量的收益，全量计时包含其他开销。

## 自动化的成本与剩余问题

三进程墙钟从 2,211.51 秒降至 2,092.78 秒，减少 5.4%。QCP 累计作业时间从 2,529.94 秒降至 2,426.67 秒，FormalEval 从 3,993.67 秒降至 3,752.65 秒。后者计入未决成本，平均每次联合判定从 13.72 秒降至 12.64 秒。整轮各测一次，同机有并行实验，不把全部时间变化归于某项优化。

在[可比的 1,489 路](../paper/evidence/modules-queries.json)上，去掉分支计数后的最后一份原生报告及原始目标摘要一致。分支查询从 83,116 降至 70,306，减少的 12,810 次都来自 SMT 回退，回退从 26,012 降至 13,202。328 路减少、1,161 路持平。另 5 路报告有变，28 路两轮均无原生报告，未计入这个比较。

[定义加载](../paper/evidence/modules-definitions.json)使用相同的 1,440 个上下文和 32 项缓存。解析次数从 1,330 降至 171，定义环境与拒绝结果逐项一致。两次运行耗时中位数从 1.52 秒降至 1.25 秒。固定工作量下，更大的收益来自编译依赖复用。

[上轮未决查询](../paper/evidence/modules-vcs.csv)在原始文件、根、布局、依赖、绑定和查询均一致的条件下逐项对齐。964 条里有 104 条新获内核证明，涉及 8 个输入，含 67 条返回、32 条部分蕴涵和 5 条蕴涵。其中 94 条上次超时。64、25 和 10 条分别来自三道 FormalEval 题，另 5 条在两条 QCP 规约上，这两条还有其他义务。[反向核对](../paper/evidence/modules-reverse.csv)显示，860 条仍未决，新执行增加 57 条，合计 917 条。没有原已通过而本轮重开的查询。

### 先解决哪些问题

[按输入合并剩余义务](../paper/evidence/modules-automation.json)后，157 次未决中 75 次已经退出，82 次没有完整退出。39 次仅 inline 通过，17 次仅 modular 通过，100 次两路均未决，另 1 次没有运行 modular。

1. **先按还差几步可以决定一次调用排优先级。** 已有一路通过的 56 次中，另一路有未决查询的 34 次共 415 条，24 次至多 8 条，7 次仅 1 条。可以优先对短批次做完整的根覆盖，再对大批次按声明依赖切分，核验切分前后的原目标身份。优化目标应记录每分钟新增的联合判定数。
2. **让长执行复用路径前缀。** 另外 12 次在入口证明后超时。[展开对照](../paper/evidence/modules-depth.json)独立选择此前耗尽 64 轮的 12 次输入，统一提高到 2,048 轮，保留 30 秒执行时限。4 次通过，8 次两路都在入口证明后超时，6 个作业累计 306.18 秒。应测量重复复制、比较前缀的开销，保留每轮不变式与独立调用的证据。
3. **保留不能自动确定的边界。** 单路通过的其余 10 次涉及读取权限 5 次、调用权限 1 次、绑定 3 次和返回类型 1 次。缺少调用权限时，不能用实际可读的字节代替授权。两路都卡住的情况优先区分未建立入口、缺少候选、权限和执行预算，再决定是否需要 ITP。

## 与 Fulminate 对照

本轮重新运行了 TeSpec，Fulminate 一侧沿用[上一轮已实测的原始 CN 和诊断运行](../benchmark/comparison/effects/README.md)。逐项核对驱动、实参、对象范围和指针关系。较严格的一层还核对删除注解、空白与预处理指令之后的函数签名、函数体和局部辅助函数。相同代码仍可能有不同规约、头文件和机器整数语义。编译失败、链接失败和异常停止分列，均不计作逻辑 UNKNOWN。


### FormalEval

[逐项对照](../benchmark/comparison/modules/formaleval.csv)中，110 题的 273 个调用同时有两种规约，82 题的 209 个调用通过同代码筛选。其余 94 个仅有 QCP 的调用不计入工具对照。

| 范围 | 原始 Fulminate 有判定 | 补充配置有判定 | TeSpec 上轮 → 本轮有判定 | 本轮 UNKNOWN |
| --- | ---: | ---: | ---: | ---: |
| 全部配对 273 | 80 | 150 | 238 → 243 | 30 |
| 同代码 209 | 47 | 111 | 182 → 187 | 22 |

在同代码的 209 个调用里，原始 Fulminate 有 160 次构建失败、2 次异常停止。两边共同判定 46 次，全部一致。TeSpec 单独判定 141 次，Fulminate 单独判定 1 次，双方都未给出判定 21 次。补充配置经过参数补全和生成代码修复，双方共同判定 110 次，其中 106 次一致，4 次 CN 报资源泄漏。见[作用域对照](../benchmark/comparison/effects/README.md)。剩下 1 次 Fulminate 有判定而 TeSpec 未决的输入需要执行 1,101 轮，主实验触及 64 轮上限，单独提高上限后超时。

[链接诊断](../benchmark/comparison/modules/links.csv)里，原始配置同代码的 25 次链接失败都涉及实际由 TeSpec 用规约给出效果的符号，25 次全部双路通过。这里的优势是没有被调方实现时仍能检查用户的关系规约。相同符号不能推出两边声明等价。

原始 Fulminate 在同代码、成功启动的 49 次调用上，插桩到执行各阶段合计 28.5 秒，含执行 16.4 秒。这些调用对应 TeSpec 的 20 个完整作业，两路检查累计 268.6 秒。TeSpec 在这些输入上花费更多时间，包含符号续执行和逻辑证明。

### 45 组 CN–QCP

[1,505 个配对](../benchmark/comparison/modules/legacy.csv)对应 1,493 个不同的 QCP 调用。45 组中有 44 组有合格配对。TeSpec 的两路状态和联合状态逐项与上轮相同，双 worker 墙钟从 1,346 秒变为 1,323 秒。

| 检查 | PASS | FAIL | 安全诊断 | UNKNOWN |
| --- | ---: | ---: | ---: | ---: |
| inline | 1,086 | 382 | 29 | 8 |
| modular | 1,086 | 390 | 29 | 0 |
| 联合 | 1,086 | 390 | 29 | 0 |
| 适配当前版本的 CN | 1,093 | 412 | 0 | 0 |

原 CN 运行成功启动 372 次，另有 1,126 次插桩失败和 7 次链接失败。适配后的 CN 能检查全部配对，和 TeSpec 的 1,476 个规约判定全部一致。余下 29 个 TeSpec 安全诊断在适配版 CN 对应 7 次通过、22 次失败。inline 的 8 个未决由 modular 找到反例。两边的联合未决都为零。不能据此得出 TeSpec 的 UNKNOWN 在所有条件下都更低。

## 重做实验

[上轮基线](relations.md)和本轮使用相同的主实验预算。主实验使用 TeSpec `7e89fde896` 的执行代码、sac `7c7e13c844e5e59fee13838134de7b70b02824d2` 和 SMT `2cb25d2e32f48a069cac28c4b1942fc8c756ab65`。原生 Release 与发行版 Linux 执行器采用相同源码，二进制哈希分别见[主表](../paper/evidence/modules.json)与[构建记录](../bin/tespec-symexec.build.json)。外部调用、入口恢复、求解器和归档分析用同一套规则处理两个语料库。

用仓库内数据复算表格和验证定理可运行以下命令。

```sh
python3 paper/scripts/audit-effects.py
python3 paper/scripts/audit-observations.py
python3 paper/scripts/audit-observations.py --series instantiation
python3 paper/scripts/audit-observations.py --series footprints
python3 paper/scripts/audit-observations.py --series relations
python3 paper/scripts/audit-observations.py --series modules
bash paper/build-popl.sh
```

要重做实验，按[驱动生成步骤](main-study.md#复跑)准备 `$QCP` 和 `$FE` 两个入口清单，按[配对步骤](../benchmark/comparison/effects/README.md)准备独立的 CN 原始运行记录及其诊断分支。`$OLD` 和 `$OLD_ALL` 分别指上轮保留原始报告的主实验目录与 CN 配对目录。`$EXE` 和 `$RUNTIME` 分别指当前平台的执行器、QCIP 运行目录。各结果目录需使用新路径。

```sh
b=tools/benchmark
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series modules --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
python3 "$b/branch_queries.py" --series modules "$OLD" "$NEW" "$DATA"
python3 "$b/entry_recovery.py" --series modules "$OLD" "$NEW" "$DATA"
python3 "$b/module_study.py" "$OLD" "$DATA/paper/evidence/modules-sharing.json"
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" \
  --jobs 2 --memory-scope caller
python3 "$b/automation.py" "$NEW" "$DATA" --series modules
python3 "$b/depth_study.py" "$DATA/depth" --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/depth/depth.json" "$DATA/paper/evidence/modules-depth.json"
python3 "$b/word_controls.py" "$NEW" "$DATA/controls"
cp "$DATA/controls/words.json" "$DATA/paper/evidence/modules-words.json"
python3 "$b/owned_evidence.py" "$OLD_ALL" "$ALL" "$DATA/paper/evidence/modules-owned.json"
python3 "$b/definition_reuse.py" "$NEW" "$DATA/paper/evidence/modules-definitions.json"
python3 "$b/effect_reuse.py" "$DATA/paper/evidence/modules-sample.json" --repeats 2 --proof-ms 60000 --sample-per-suite 3 \
  --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
python3 "$b/effect_reuse.py" "$DATA/paper/evidence/modules-reuse.json" --repeats 2 --proof-ms 60000 --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" \
  --tasks fe/p090_next_smallest fe/p013_greatest_common_divisor
```

加载 CN 配套环境后，在 `$CN` 下使用 `fe` 和 `primary` 两个实验目录。`$FORMAL_EVAL` 指向固定的 FormalEval 检出，`$RECEIPT` 是 CN 工具链构建记录。

```sh
tables="$DATA/benchmark/comparison/modules"
mkdir -p "$tables"
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series modules --data "$DATA"
```
