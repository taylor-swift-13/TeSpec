# 按一次完整调用衡量规约检查的自动化

[765 个 C 入口](../paper/evidence/trails-c-main.csv) · [QCP 逐条结果](../regression/qcp-398/trails.csv) · [FormalEval 逐例结果](../benchmark/formaleval/trails.csv) · [剩余义务](../paper/evidence/trails-remaining.csv) · [上版对照](conditions.md)

**同一构建、相同限额下，首轮判定 685 / 765（89.54%），[独立复测](../paper/evidence/trails-repeat.json)判定 708 / 765（92.55%）。** 上版判定 701 个。QCP 两轮均比上版多判定 5 个。FormalEval 首轮比上版少判定 21 个，复测比上版多判定 2 个。两轮都未解决的 52 个输入最值得分析。下文单列首轮之后追加预算的效果。

判断预算是否值得追加，要看还差哪些证据才能判定整次调用。若本地归约失败，先区分“原目标没来得及证明”和“缺少证明依据”。前者可以用同一输入检验预算策略，后者需要补充数学定义、资源约束或证明。两类输入在最终诊断中都可能显示定义不透明。

## 如何计数

398 条 QCP 规约各有一次具体调用，FormalEval 的 147 道题提供 367 次调用。每个 C `main` 初始化对象并执行到目标调用。两路复用实参、对象内容、未初始化区域和别名关系。实验保留语料自带的 6 份外部函数体，不读取归档逻辑绑定、类型提示和示例答案。全程关闭 ITP。

* inline 运行可见实现，检查实际到达的每轮循环不变式。检查不改变状态，普通断言跳过。遇到声明时，允许提出一个具体后继，仍须证明它满足规约。
* modular 使用调用规约，对普通断言和循环不变式生成证明义务。选定一个入口后，调用者必须覆盖规约允许的所有后继。
* 一次调用的所有必要义务均有证据才计 PASS。有合法入口、完整前缀和违反证据时计 FAIL。只有所有合法入口绑定都被排除才计 INVALID。其余为 UNKNOWN。自动判定率用 PASS 加 FAIL 除以全部输入。两次尝试之间不拼接部分结论。

计时与此前的 [761 个 C 驱动和 4 个数值回调](../paper/evidence/trails.json) 保持一致。另跑这 [4 个回调的 C 驱动](../paper/evidence/trails-callbacks.json)，下表只用 C 入口的结果。每格依次为 PASS / FAIL / INVALID / UNKNOWN。确认出口指 inline 已确认实际返回值和终态。

| 集合 | 版本 | 确认出口 | inline | modular | 联合 | 按成本加深后联合 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| QCP | 上版 | 386 | 366 / 6 / 0 / 26 | 359 / 5 / 0 / 34 | 357 / 7 / 0 / 34 | 357 / 7 / 0 / 34 |
| QCP | 本版 | 387 | 369 / 6 / 0 / 23 | 362 / 5 / 0 / 31 | 362 / 7 / 0 / 29 | 362 / 7 / 0 / 29 |
| FormalEval | 上版 | 339 | 338 / 0 / 5 / 24 | 338 / 0 / 5 / 24 | 337 / 0 / 5 / 25 | 343 / 0 / 5 / 19 |
| FormalEval | 本版 | 335 | 320 / 0 / 5 / 42 | 319 / 0 / 5 / 43 | 316 / 0 / 5 / 46 | 322 / 0 / 5 / 40 |
| 合计 | 上版 | 725 | 704 / 6 / 5 / 50 | 697 / 5 / 5 / 58 | 694 / 7 / 5 / 59 | 700 / 7 / 5 / 53 |
| 合计 | 本版 | 722 | 689 / 6 / 5 / 65 | 681 / 5 / 5 / 74 | 678 / 7 / 5 / 75 | 684 / 7 / 5 / 69 |

核对所有驱动、程序和入口。两版共同确认的 719 个出口返回值和终态堆全部相同。本版新增 3 个确认出口，失去 6 个。首轮联合判定新增 6 个、失去 22 个。75 个未决输入中 37 个已有确认出口。10 个只剩 modular 未决，3 个只剩 inline 未决，62 个两路未决。

最初受声明阻断的 169 个输入中，168 个有候选返回，165 个确认出口，154 个两路通过。其余 15 个中，1 个缺入口，1 个在 modular 入口证明后超时，13 个只剩证明。433 次动态调用中有 320 次在本地闭合，43 次只需核验借用，3 次只需证明前件。另有 67 次需要出口守卫，其中 16 次还需核验借用，6 次还需证明前件。详见[总表](../paper/evidence/trails.json)和[调用绑定](../paper/evidence/trails-bindings.json)。

## 相同限额下能复现多少

[完整复测](../paper/evidence/trails-repeat.json)从头运行全部 545 个作业。逐项核对程序、C 驱动、入口、布局、执行器、运行库和证明策略。每行沿用 PASS / FAIL / INVALID / UNKNOWN 的顺序。最后一行是 FormalEval 的子集。

| 复测集合 | 确认出口 | inline | modular | 联合 | 两轮均有相同判定 |
| --- | ---: | ---: | ---: | ---: | ---: |
| QCP | 387 | 369 / 6 / 0 / 23 | 362 / 5 / 0 / 31 | 362 / 7 / 0 / 29 | 369 / 398 |
| FormalEval | 341 | 339 / 0 / 5 / 23 | 339 / 0 / 5 / 23 | 339 / 0 / 5 / 23 | 316 / 367 |
| 合计 | 728 | 708 / 6 / 5 / 46 | 701 / 5 / 5 / 54 | 701 / 7 / 5 / 52 | 685 / 765 |
| 原受声明阻断 | 169 | 169 / 0 / 0 / 0 | 169 / 0 / 0 / 0 | 169 / 0 / 0 / 0 | 154 / 169 |

首轮 685 个判定全部复现。722 个共同确认的返回值与终态堆逐项一致。QCP 的两路结果逐条相同。FormalEval 有 23 个 UNKNOWN 转为 PASS，其中 20 个首轮只缺证明，另外 3 个分别停在入口、入口证明后的执行超时和外部调用。全部示例都得到判定的 FormalEval 题目从 124 道增至 133 道。复测的 169 个外部调用输入全部通过。两轮都通过的是 154 个。

两轮都未决的 52 个输入，各路停止原因也相同。18 个只剩原始 VC，12 个达到循环上限，9 个无法确认具体入口。其余 13 个涉及绑定与权限、回调规约、候选构造或返回类型。用文末的 `--breakdown` 可按首次停止原因复核。首轮计时为 7,619.82 CPU 秒、2,513.09 墙钟秒，复测为 5,510.85 CPU 秒、1,312.96 墙钟秒。两次运行主机负载不同。仅凭这两次观测无法区分负载、缓存和证明搜索各自的影响。

## 能重复使用哪些信息

**搜索回溯需要同时恢复值和类型。** 一次匹配可能直到最后才发现某个类型方程无法成立。策略引擎记录本层进入前的绑定和未解类型方程，失败时同时退回，找到完整见证后再复制结果。[抽象机证明](../paper/theory/PatternRollback.v)要求新键不重名、按键查询和候选顺序固定，证明这种实现与每步复制选择同一个首个成功见证，且不重复取用同一资源。证明范围不包括 C 分配器或哈希表的实现。

**跨调用需要保留部分初始化状态。** 对新存储，逐个检查每个单元的范围、互斥性与权限，后续执行暂时保留未初始化的整段描述。写入前缀后，下次调用可能既要求这个前缀，也要求尚未写入的尾段。只展开一侧会让等价的两份描述无法匹配。试跑时有两个原本通过的输入因此停在调用处。现在将双方的工作副本同时展开，按类型和地址消费单元，在原始 VC 上核验完整前件与剩余堆。局部数组出作用域时，只有存储单元互不重复、覆盖完整才能释放。见[不依赖原题的回归](../tests/test_effect_columns.py)。

**在整批 VC 中保留每个目标自己的求解机会。** 若有闭合的量化测试，先做可计算的检查，避免同一批次里其他目标的泛化尝试耗尽它的时间。遇到递归折叠结果为空，先尝试归纳证明原序列与累积参数都必须为空，再从该引理反推绑定。归纳失败时保留原问题。能构造候选、能合法继续执行、能证明整次调用是三个不同的进度点。

## 如何分配追加预算

下表以首轮为起点，只统计各组预先选中的输入，支付的时间包括同作业内的其他输入。一项策略找到的完整判定可以计入累计列。独立复测、统一加深对照和单个 VC 的串行复查均不参与累计。

| 阶段 | 选中输入 | 新增判定 | 累计判定 | 剩余 UNKNOWN | 追加秒数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 首轮 | 765 | 685 | 685 | 75 | — |
| [按成本加深](../paper/evidence/trails-scheduled.json) | 6 | 6 | 691 | 69 | 37.78 |
| [同预算完整重试](../paper/evidence/trails-completion.json) | 3 | 3 | 694 | 66 | 28.86 |
| [只剩预算问题的作业](../paper/evidence/trails-budget.json) | 12 | 11 | 705 | 55 | 338.10 |

1. 循环上限由 64 升至 2,048 时，用已经到达上限的执行时间乘以 32，超过执行预算则跳过。[统一加深对照](../paper/evidence/trails-depth.json)对全部 12 个输入花费 606.15 秒，7 个通过。4 个原先在执行阶段超时的长循环全部确认了返回值和终态，1 个联合通过，其余 3 个仍需证明返回义务。统一加深比默认调度多出的这个判定未计入上表。
2. 已证入口后执行超时，或完整执行中一路通过、另一路只剩一个原始目标时，以原预算重跑同一作业中的所有输入。此次实际执行 7 个输入，选中的 3 个全部通过。
3. 检查每个未决分支。仅当所有剩余目标均已提交，且证据中的停止原因都是超时或尚未开始就耗尽预算时，才进入下一轮。17 个输入符合条件，排除前两组涉及的作业后剩 12 个。连同同作业的其他输入共执行 25 个。核对相同初态、原有终态、原始目标和证明记录，81 条目标中 79 条通过 Rocq 检查，11 个输入联合通过。另一个输入仍未决。这个策略是在观察本轮超时后提出的实验，没有设为默认。

[首轮的逆向核对](../paper/evidence/trails-reverse.csv)显示有 100 条目标在上版通过、本版未决。[串行复查](../paper/evidence/trails-automation.json)中 99 条在同一原始目标上重新得到证明。另 1 条因入口证明后执行超时而没有再次生成，记作 `ABSENT`。一次目标缺失不能算作该目标的通过，也不能据此得出目标本身为假。

[前两项追加实验后](../paper/evidence/trails-remaining.csv)还有 66 个输入、390 条已提交的未决 VC，其中 161 条直接受预算限制。扣除第三组取得双路 PASS 的 11 个输入，剩下 55 个输入和 311 条已提交的未决 VC。29 个输入的阻塞发生在提交证明之前，25 个只剩证明，1 个兼有两类问题。此处“提交之前”只描述当前卡住的步骤。已完成部分执行甚至已取得出口的输入仍可能缺少下一项证明所需的前提。原 169 个输入中三种补跑合计后 165 个通过。

## 成本对照

首轮总 CPU 时间从 8,587.03 降到 7,619.82 秒（减少 11.3%），545 个作业的墙钟耗时中位数从 5.37 降到 4.01 秒。首轮覆盖率也下降了。测量期间主机有其他编译任务，上版的墙钟发生跳变，两轮墙钟总时长不宜用来估计吞吐量。

[定义加载](../paper/evidence/trails-definitions.json)在 1,490 个请求中将解析次数从 1,405 降到 176，墙钟时间中位数只减少 0.42 秒。[入口证明](../paper/evidence/trails-admissions.json)的 808 次请求共编译 404 次。入口之后的[共享记录](../paper/evidence/trails-requests.json)显示，890 次证明请求节省 113 次编译，326 次成功转换节省 71 次编译。[交叉重放](../paper/evidence/trails-cost.json)在 11 个调用上将目标编译从 48 次降到 36 次，CPU 时间中位数从 90.14 秒降到 77.57 秒。[依赖前缀共享](../paper/evidence/trails-prefix.json)将 30 次编译降到 23 次。

* [执行器交叉复跑](../paper/evidence/trails-native.json)取上版触及循环上限的 12 个输入，固定同一份生成代码、参数、内存与 64 轮上限。每路交换两个执行器的运行顺序。所有执行都停在同一个上限。20 路包含 4,302 条 VC，完整的 `spec_test` 记录逐项相同，平均 CPU 时间从 36.25 秒降至 19.46 秒。另 4 路把 12 次分配从符号后继转为具体效果。796 个目标的路径条件发生变化，未计入同结果的性能比较。
* [编译器查询交叉复跑](../paper/evidence/trails-lookup.json)取上版 348 个作业中保留的 913 个原始证明请求和 326 个成功的目标转换请求，包含缓存命中。相同环境内每个作业只查询一次编译器。每轮路径和版本探测各从 1,239 次降至 348 次，1,239 次编译器摘要检查全部保留。只测发现编译器所需的平均 CPU 时间，从 88.50 秒降至 32.84 秒。没有计入编译目标的时间。
* 两个实验都在共享机器上进行。前者仅测原生执行，后者仅测工具发现。二者都不能代替完整作业的耗时对照。

## 哪些入口缺少语义依据

[八个入口的独立重放](../paper/evidence/conditions-opaque.json)在上版冻结的原始目标中抽取资源声明及全部五条转移规则，将每个资源解释成在任意堆上都为假。这与仅在空堆上成立的 `emp` 不同。Rocq 检查了所有转移规则，八个前件在这个解释下均不成立。拆分、归还和借用消耗已有资源，无法凭空产生第一个资源。见[抽象证明](../paper/theory/OpaqueResource.v)。

[另一项检查](../paper/evidence/literal-audit.json)还使用了拆分公理里的具体载荷约束。允许任意字符串键却要求所有载荷字节均为正，取含零字节的键即可排除拥有该资源的堆。前者只给出一个反模型，后者依赖 Auto 信任范围以外的库公理。两种诊断均不回填 INVALID。

## 下一步优先做什么

1. **按整次调用分配预算。** 以一个固定入口的联合判定为目标。每组剩余 VC 记录依赖、已消耗的 CPU 时间和停止原因。若尚缺的证据全都可以重试，按预计能完成的调用数除以额外成本排序。多次调用依赖同一项证明时，成本只算一次。仍要保留墙钟上限，防止单个任务长期占用工作进程。
2. **先确认有无可用的证明依据。** 对声明列出产生资源和消耗资源的规则。若一组资源之间只会互相转移，先检查有没有初始来源。能构造反模型时，报告缺失的条件。只有在目标和上下文完整时才考虑 ITP。给缺少解释的入口追加时间，无法补出缺少的前提。
3. **对照实验固定总预算。** 同一批驱动交替运行现有策略与新调度器，固定工作进程数和 CPU 总额。报告每轮完整判定数、各轮都得到相同判定的输入数、每个新增判定的成本和结论冲突。另列执行、定义加载和证明各自的成本。上述三组追加实验使用额外时间，只能用于选择下一步要检验的策略。

## 与 Fulminate 对照

按 C 函数签名、函数体、局部辅助代码和具体输入配对，规约与机器算术仍可能不同。这里的未判指没有给出 PASS 或 FAIL，包含前件不满足、安全诊断和构建失败。TeSpec 重新执行原 CN 集的 1,493 个不同调用。Fulminate 使用已复核的原有运行记录。见[逐项配对](../benchmark/comparison/trails/)和[可判定性分析](../paper/evidence/trails-paired-availability.json)。

| 同一份 C | 输入 | TeSpec 未判 | 对照未判 | 仅 TeSpec 判定 | 仅对照判定 | 共同判定 | 共同判定中一致 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| FormalEval 原生 | 209 | 18（8.61%） | 162（77.51%） | 148 | 4 | 43 | 43 |
| FormalEval 补助 | 209 | 18（8.61%） | 98（46.89%） | 87 | 7 | 104 | 100 |
| CN 原生 | 1033 | 29（2.81%） | 751（72.70%） | 745 | 23 | 259 | 256 |
| CN 移植 | 1033 | 29（2.81%） | 0（0.00%） | 0 | 29 | 1004 | 1004 |

固定这 209 个 FormalEval 输入，TeSpec 在[独立复测](../paper/evidence/trails-repeat.json)中判定了 204 个，其余为 4 个 INVALID 和 1 个 UNKNOWN。原来受声明阻断的 116 个输入，首轮判定 108 个，复测全部判定。原生 Fulminate 有 25 个匹配输入因缺少分配函数而链接失败，这些输入在两轮都通过了 QCP 检查。

只看原生 Fulminate 能启动的 49 个调用，TeSpec 首轮判定 45 个，复测判定 48 个，Fulminate 判定 47 个。两轮分别有 43、46 个共同判定，结论全部一致。运行时检查的成本更低。这个子集上的领先关系会随运行改变，不能据此断言 TeSpec 在可执行的输入上有稳定优势。

移植后的 CN 在匹配的 C 代码上未判为零。TeSpec 的 29 个安全诊断中，16 个涉及权限，3 个是未初始化读取，1 个是空地址读取，9 个是有符号溢出。它们没有给出正常返回后的规约结论。见[首次访问复核](../benchmark/comparison/trails/access.json)和[算术义务](../paper/evidence/trails-safety.json)。跨全部 1,505 个配对，另有 3 个实现不同的输入未决。

## 复核与重跑

```sh
python3 paper/scripts/audit-observations.py --series trails --open-inputs paper/evidence/trails-open.csv
python3 paper/scripts/check-completion.py --series trails
python3 paper/scripts/paired-availability.py --series trails --check
python3 paper/scripts/check-call-tables.py
python3 tools/benchmark/budget_replay.py paper/evidence/trails-budget.json --audit
python3 tools/benchmark/paired_repeat.py paper/evidence/trails-repeat.json --audit
python3 tools/benchmark/paired_repeat.py paper/evidence/trails-repeat.json --breakdown
python3 paper/scripts/check-lookup.py paper/evidence/trails-lookup.json
python3 tools/benchmark/native_cost.py
python3 tools/benchmark/opaque_model.py
bash paper/build-popl.sh
```

[主实验准备流程](bridges.md#复核与重跑)给出清单来源。[前一版协议](conditions.md#复核与重跑)给出完整重试命令。[论文复现实验](../paper/README.md)给出两组成本对照和独立模型检查的命令。用新目录和同一套执行器、逻辑库、驱动清单运行两次。保留两次的原始目录与证明产物。`--audit` 核对已发布表格，重新提取时才会核对原始作业、驱动和证明策略。

```sh
set -eu
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
for study in "$PRIMARY" "$REPEAT"; do
  mkdir -p "$study"
  /usr/bin/time -p python3 tools/benchmark/main_study.py "$study/final" \
    --without-hints --callback-fallback --workers 3 --first-suite fe \
    --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" >"$study/final.log" 2>&1
  python3 tools/benchmark/callback_study.py "$study/callbacks" \
    --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
done
python3 tools/benchmark/paired_repeat.py "$REPEAT/comparison.json" \
  --primary "$PRIMARY/final" --repeat "$REPEAT/final"
python3 tools/benchmark/budget_replay.py "$PRIMARY/final" "$BUDGET" --run \
  --binary "$EXE" --runtime "$RUNTIME" --qcp "$QCP" --fe "$FE"
python3 tools/benchmark/budget_replay.py "$PRIMARY/final" "$BUDGET" --verify
```
