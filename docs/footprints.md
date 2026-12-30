# 哪些外部调用可以自动检查

[论文](../paper/popl.pdf) · [主实验汇总](../paper/evidence/footprints.json) · [398 条 QCP](../regression/qcp-398/footprints.csv) · [147 道 FormalEval](../benchmark/formaleval/footprints.csv) · [上轮基线](instantiation.md)

**169 个曾经卡在外部声明的输入，全部取得有证据的返回值和终态。** 相比上轮，完整退出从 162 增至 169，inline 通过从 144 增至 151，双路通过仍为 135。新增执行都暴露了 modular 尚未解决的问题。另一个独立变化来自 45 组 CN–QCP 配对，联合 UNKNOWN 从 10 降到 0，保留 29 个安全诊断。

## 一次输入只记一个联合判定

所有结果截至 Auto，允许自动构造并由 Rocq 检查的证明，未调用 ITP 生成证明。通过要求同一合法入口、完整的 inline 退出和两路通过。失败需要至少一路确认的反例。退出计数要求实际返回、终态内存和外部调用守卫全部确认。程序已退出时，客户端仍可能有待证明的义务。

每格依次为 PASS / FAIL / UNKNOWN。外部调用子集取自最初由符号外部结果阻断的 169 次 FormalEval 调用，按当时的判定预先固定，已经包含在 367 次调用中。

| 语料和版本 | 完整退出 | inline | modular | 联合 |
| --- | ---: | ---: | ---: | ---: |
| QCP 398，最初 | 347 | 298 / 6 / 94 | 312 / 5 / 80 | 284 / 7 / 107 |
| QCP 398，单元匹配 | 351 | 299 / 6 / 93 | 313 / 5 / 79 | 285 / 7 / 106 |
| QCP 398，上轮 | 352 | 312 / 6 / 80 | 313 / 5 / 79 | 290 / 7 / 101 |
| QCP 398，本轮 | 352 | 312 / 6 / 80 | 313 / 5 / 79 | 290 / 7 / 101 |
| FormalEval 367，最初 | 128 | 127 / 0 / 240 | 245 / 0 / 122 | 126 / 0 / 241 |
| FormalEval 367，单元匹配 | 291 | 255 / 0 / 112 | 249 / 0 / 118 | 243 / 0 / 124 |
| FormalEval 367，上轮 | 291 | 272 / 0 / 95 | 267 / 0 / 100 | 262 / 0 / 105 |
| FormalEval 367，本轮 | 301 | 282 / 0 / 85 | 267 / 0 / 100 | 262 / 0 / 105 |
| 外部调用子集 169，最初 | 0 | 0 / 0 / 169 | 117 / 0 / 52 | 0 / 0 / 169 |
| 外部调用子集 169，单元匹配 | 162 | 127 / 0 / 42 | 121 / 0 / 48 | 116 / 0 / 53 |
| 外部调用子集 169，上轮 | 162 | 144 / 0 / 25 | 139 / 0 / 30 | 135 / 0 / 34 |
| 外部调用子集 169，本轮 | 169 | 151 / 0 / 18 | 139 / 0 / 30 | 135 / 0 / 34 |

398 条中有 394 个 C main，全部捕获成功，联合结果为 290 / 7 / 97。原有的 6 个外部实现保留。1035、1049、1050、1077 的函数指针只有数值地址，缺少可调用符号，沿用绑定单列，四条均未决，其中 1050 的 modular 未运行。FormalEval 147 道题共 367 个 C main，全部捕获。新旧两轮共 761 个驱动，程序、输入和实际入口逐项一致。

765 个输入中，联合自动判定 559 个（73.1%），其中 552 个 PASS、7 个 FAIL。只计 C 驱动为 559/761（73.5%）。联合结果和上轮逐条相同，没有新增已确认反例。原有 643 个完整退出的返回和终态观测逐一一致。FormalEval 新增 10 个完整退出和 10 个 inline 通过，其中 7 个在外部调用子集内。所有输入均获联合判定的题目仍为 97/147。

外部子集的 169 次测试分布在 71 道题中，触发 435 次外部效果。322 次直接归约，43 次借用资源，3 次另证调用前提，45 次另证纯后置条件，22 次同时核验两项，其中 16 次借用资源。没有遗留外部守卫。

## 如何安排下一轮自动化

[未决输入与具体原因](../paper/evidence/footprints-automation.json)从每个原始报告提取未完成的检查。以联合 UNKNOWN 为分母。最终还需要哪一路，可以从两个状态直接看出。

| 集合 | 只差 inline | 只差 modular | 两路均未通过 | 合计 |
| --- | ---: | ---: | ---: | ---: |
| QCP | 23 | 21 | 57 | 101 |
| FormalEval | 5 | 20 | 80 | 105 |
| 合计 | 28 | 41 | 137 | 206 |
| 其中的外部调用子集 | 4 | 16 | 14 | 34 |

206 个未决输入中，112 个尚无完整退出，94 个已经退出。69 个只差一路的输入里，50 个停在剩余 VC，8 个在入口核验后执行超时，11 个涉及绑定、权限、帧或类型。50 个中，15 个仅剩一个 Auto 查询，9 个为蕴涵，6 个为返回条件。一条查询可能关联多个原始根。

外部子集尤其能说明为什么要分阶段看结果。34 个未决输入都有完整退出。modular 未决 30 个，其中 14 个有剩余 VC，16 个标为 `concrete_entry_unavailable`。逐份检查原始目标、清单和证明摘要发现，后面这 16 个的 Require 都已获内核确认，超时发生在此后的 QCP 执行。另有 4 个输入已经通过 modular，inline 仍有 12 个蕴涵查询。外部子集全部 459 个 modular 未决查询中，402 个集中在 3 个输入。这 3 个输入适合用来测量路径剪枝的效果。即使全部解决，最多也只能多判定 3 个输入。

**先解决能改变整条规约结论的共同义务。** 在 QCP 只差一路的 44 条中，20 条 inline 和 14 条 modular 都停在残余 VC。另 10 条涉及 3 个逻辑绑定、5 个读权限、1 个边界帧和 1 个调用返回类型。对同一位置的一组蕴涵，先在共享前件上消去等式、识别矛盾，再用确定的地址和长度反推存在见证。证明时仍回到每个原始根。试验的主要指标是相同输入上新增的联合判定数、撤销的判定数及总耗时。只减少某个大任务里的 VC 数可能不增加一个判定。

**将同一组关系用于构造和排除。** 例如某条声明要求输出为输入的排列，还要求对输出的任意排列，按数学定义排序后都等于该输出。inline 可对候选做有限覆盖。modular 有另一个机会，若已知输入与输出互为排列，可以把输入代入这个全称前提，得到客户端可用的等式。只有通过证明的前提才能剪掉分支。这样既能消去一批不可能的后续执行，又保留所有合法输出。优先处理有限序列切分、前缀和分离的帧，无法确认覆盖的情况交给原证明目标。

**按代价共享工作。** 对相同逻辑环境复用定义和依赖编译，对具有相同前件的目标共享已证引理。把耗时异常的一组目标单独排队，避免单次超时丢失其他已得的证据。执行失败、求解器未决、局部反模型和已确认反例应始终分列。

## 上轮未决的原始 VC

[逐目标对照](../paper/evidence/footprints-vcs.csv)按输入、检查模式和 VC 编号对齐，逐项核对原始目标、证明根、依赖、布局、逻辑绑定和查询。一个查询可关联多个根。新生成的 VC 即使通过也不能直接算作证明了旧目标。

上轮 910 个未决查询中，893 个可逐项比较，17 个目标或上下文有变化。相同查询中，874 个仍未决，19 个取得内核证明，分布于 5 个输入，含 11 个调用守卫和 8 个蕴涵。19 个中有 16 个上轮曾超时，不能将变化全归因于策略。

[反向对照](../paper/evidence/footprints-reverse.csv)从本轮 1,154 个未决查询出发。除 874 个相同且未决和 17 个有变化的查询外，有 6 个上轮有证明的 QCP 蕴涵在本轮超时。其余 257 个来自一次上轮执行超时的 modular 检查，和[上轮独立重放](../paper/evidence/instantiation-repeat.csv)给出的 257 个目标及上下文完全相同。完整运行能暴露更多待证目标。另有两条已获 inline 反例的输入各含一个未决 modular 查询，这两个查询计入反向对照，未计入联合 UNKNOWN 分析。

对 6 个证明超时涉及的 2 条 QCP 规约，保持执行器、输入和原预算，用单个工作进程重跑，6 个查询均恢复内核证明。一个输入的 inline 从 UNKNOWN 转为 PASS，两个联合结果仍为 UNKNOWN。见[独立复测记录](../paper/evidence/footprints-automation.json)中的 `repeated`。主表采用整批运行。

## 从一次调用得到可检查的条件

1. **用 C main 固定初态。** 在 32 位目标上运行初始化代码，直到指定调用。两路共享实参、内存、别名和入口绑定。inline 展开有实现的被调函数，核对实际访问的循环头，忽略普通断言。modular 使用被调方规约，核对断言并做循环归纳。只有声明的外部操作可从规约构造效果。主实验不提供归档的逻辑绑定、类型答案或期望返回值。
2. **固定调用者保留的内存。** 设调用前的堆为 `H`，调用者帧为 `F`。从 `H` 扣除 `F` 得到唯一的自有单元集合 `D`。即使两个谓词各自能匹配多种子堆，也能独立核对前后谓词是否都描述整个 `D`。仅在两次检查都通过且纯条件成立时，保持原样才是合法效果之一。只固定帧的断言会破坏唯一性，见[反例与证明](../paper/theory/FootprintReplay.v)。
3. **先计算候选，再证明每一次替换。** 遇到已封闭的数组内容表达式时，在原始 VC 的逻辑环境中计算整数列表。QCP 重新从空前提生成原表达式等于候选值的义务。即使调用只消耗资源，出口为 `emp`，也必须证明输入表达式。每轮最多 32 个请求，每个列表最多 128 项，最多 4 轮。计算和重放共用原执行时限。候选可以引导后续读取。证据不全时，依赖该路径的 PASS 和 FAIL 都不会生效。
4. **把可枚举的关系化为有限检查。** 对 `∀ y, Permutation y x → P y`，若 `x` 是具体序列，递归排列尾部，在所有切分位置插入表头。两方向都成立，重复元素也保留。实现对最多 5 个元素展开，至多 120 个叶子。若 `x` 仍是符号量，不能固定成 inline 选出的值。
5. **在原入口成立之后恢复精确信息。** 折叠谓词可能隐藏已知别名。对单分支、已初始化、可精确还原的固定入口，先由 Rocq 检查原始 Require 及其见证，再用自有单元重做同一模式的 QCP 检查。核对函数体、Ensure、布局、导入、调用策略、资源转移和观测。新目标只支持当前入口，原先对其他抽象堆的义务仍保留独立身份。

[最小例子](../examples/computed-effect/main.c)把整数 9 交给一个客户端。外部操作只有声明，内容由[数学定义](../examples/computed-effect/Opposites.v)给出。inline 取到 `[9, -9]`，证明替换等式并检查客户端。modular 仍从声明出发。两路都通过。[Auto 手册](auto.md#只有声明的外部调用)说明证据字段和支持范围。

### 候选错误会怎样

[负对照](../paper/evidence/footprints-words.json)覆盖本轮用到这类列表提议的全部 6 个输入。11 轮请求产生 19 个候选。六条路径的 34 个外部后置守卫均有原始 Rocq 证明，计数包含同一路径上其他调用的守卫。保持入口和执行策略不变，在每个输入最后一次出现非空列表的轮次中只改一个整数。6 次重放都实际尝试了改动值，全部留下未证守卫，确认退出数为 0。错误候选无法证明客户端有问题。

### 加深循环是否有效

[补充实验](../paper/evidence/footprints-depth.json)在上轮因展开次数耗尽的 12 个输入上，把两路上限统一从 64 改为 2,048，仍保留 30 秒执行时限。4 个输入双路通过，8 个在入口证明之后两路均超时。6 个作业串行共 299.66 秒。这组结果不替换主表。单纯增大上限会把相当一部分失败从展开次数转移到时间预算。

## 运行效率

三进程主实验的端到端时间由 2,066.46 秒变为 2,054.23 秒，CPU 合计由 7,346.64 秒变为 7,394.63 秒。各作业的双路检查时间加总，QCP 从 2,366.15 秒变为 2,360.63 秒，FormalEval 从 3,709.59 秒变为 3,683.58 秒。把未决输入的时间计入，FormalEval 每个联合判定的作业时间从 14.2 秒变为 14.1 秒。两轮均与其他任务共享机器。单次批量测量只反映当次开销。

### 定义和证明依赖的独立对照

[固定抽样](../paper/evidence/footprints-sample.json) · [五次调用](../paper/evidence/footprints-reuse.json) · [定义加载](../paper/evidence/footprints-definitions.json)

| 调用数 | 辅助编译关 → 开 | 原始目标编译 | 中位耗时关 → 开，秒 | CPU 秒关 → 开 |
| --- | ---: | ---: | ---: | ---: |
| 11 | 418 → 31 | 58 → 58 | 251.76 → 85.20 | 421.65 → 113.20 |
| 5 | 96 → 6 | 33 → 33 | 67.21 → 33.29 | 78.45 → 37.48 |

在早期有内核判定的任务中按名称 SHA-256 排序，每套语料取前三个任务，保留 11 个输入。另取 5 个输入观察重复调用。每轮从新进程启动，按关、开、开、关测量。逐次比对入口、观测、逐 VC 判定和原始目标、证明脚本及编译结果的多重集。缓存命中只节省定义、证明库和命名空间查询的辅助编译。两组耗时分别降低 66.2% 和 50.5%。这两个幅度只针对固定证明工作量下的对照，不能外推成整批提速。

重放 1,428 个带原始目标的定义环境，875 个可加载，553 个拒绝。使用 32 项语法缓存，实际解析调用从 1,318 次降至 171 次。包括逐次源文件校验的中位时间从 3.48 秒变为 3.17 秒。定义、作用域、布局和拒绝原因的摘要全部一致。

## 与 Fulminate 对照

[FormalEval 配对明细](../benchmark/comparison/footprints/formaleval.csv) · [分层汇总和阶段耗时](../benchmark/comparison/footprints/formaleval.json) · [链接缺失与当次效果](../benchmark/comparison/footprints/links.csv)

本轮重跑 TeSpec，复用已归档的 Fulminate 原生对照，按驱动、代码和输入标识核对。主要口径为端到端得到规约判定的调用数。对 CN 分列插桩、编译、链接和启动后的异常。相同 C 指删除注释、空白和预处理指令后，函数签名、函数体及局部辅助函数的词法单元相同。两套规约和机器算术仍可能不同。

| 范围 | 原始 Fulminate | 补充配置 | TeSpec 上轮 | TeSpec 本轮 |
| --- | ---: | ---: | ---: | ---: |
| 双边 110 题的 273 次调用 | 80 | 150 | 213 | 213 |
| 相同 C 的 82 题、209 次调用 | 47 | 111 | 159 | 159 |

相同 C 的 209 次调用中，原始 Fulminate 有 160 个构建失败、2 个异常结束。47 个规约判定中，TeSpec 与 46 个一致，另一个超过循环展开预算。原始链接失败的 25 个输入都能在当次 QCP 外部调用中找到对应的缺失符号，这 25 个都取得了完整退出并通过双路检查。在补充配置中，73 个链接失败符合这一条件，其中 67 个有完整退出，50 个双路通过。缺失符号对应同一操作不保证两份规约逻辑等价。

补充配置中双方共同判定 98 个输入，其中 94 个一致，另 4 个为 CN 端的作用域结束资源诊断，见[原始对照和复核](observations.md#与-fulminate-对照)。相同 C 的原始 Fulminate 各阶段合计约 57 秒，TeSpec 双路各作业合计约 1,921 秒。前者包括大量构建失败，后者承担路径与模块化证明。覆盖率优势不意味着执行速度优势。只看原始 Fulminate 已经给出规约判定的 47 个输入，TeSpec 仍少 1 个。

### 45 组 CN–QCP 配对

[1,505 对逐项记录](../benchmark/comparison/footprints/legacy.csv) · [覆盖率和安全复核](../benchmark/comparison/footprints/legacy.json) · [入口重放证据](../paper/evidence/footprints-owned.json)

45 组有 44 组符合配对条件。从 1,561 条记录保留 1,505 对，对应 1,493 次不同 QCP 调用。各版本的 C main、捕获入口和原 CN 结果逐一对齐。

| 范围与版本 | PASS | FAIL | 安全诊断 | ERROR | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: |
| 全部，上轮 | 1,076 | 390 | 29 | 0 | 10 |
| 全部，本轮 | 1,086 | 390 | 29 | 0 | 0 |
| 相同 C 的 1,033 对，两轮相同 | 614 | 390 | 29 | 0 | 0 |

新增的 10 个判定都来自 C 实现不同的配对。3 个 inline 通过依赖同一区域的两个资源视图，1 个需要在循环头归约命名整数常量。另 6 个 modular 通过依赖原始入口证明和精确重放，保留 2 个调用者单元，交出 6 或 8 个自有单元。12 个新 VC 通过，旧的 12 个抽象目标没有被计为已证明。另 24 次重放尝试未给出结论。全部输入都有规约判定的组数由 35 增至 37。双进程耗时从 1,265.96 降至 1,216.91 秒。

inline 单独仍有 8 个 UNKNOWN，modular 在这 8 个输入上确认了 FAIL。联合 UNKNOWN 为 0 不代表所有路径都已完成。原始 Fulminate 有 372 对进入执行，另有 1,126 对插桩失败、7 对链接失败。适配已安装版本后，Fulminate 给出 1,093 个通过、412 个失败。TeSpec 的 1,476 个规约判定与适配版逐项相同。其余 29 个安全诊断在适配版得到 7 个通过、22 个失败，保留原始 `CRASH` 分类。双方在这批配对上均无 UNKNOWN，适配版给出的规约判定更多。

## 重做实验

[上轮基线](instantiation.md)和本轮使用相同的执行预算。本轮主实验冻结 TeSpec `54cbf97c48`，使用 sac `aaebce4acbdd380b7ba0ca57ba8741a26d29979c` 和 SMT `2cb25d2e32f48a069cac28c4b1942fc8c756ab65`。原生 Release 与发行版 Linux 执行器采用相同源码，二进制哈希分别见[主表](../paper/evidence/footprints.json)与[构建记录](../bin/tespec-symexec.build.json)。`e5dc52a780` 修正单路报告中完整执行的汇总时间点。冻结版单路报告过早合计时只有 609 个完整退出。主表始终按每条记录在守卫检查后的 `instance.complete` 统计，得到 653 个。

用仓库内数据复算表格和验证定理可运行以下命令。

```sh
python3 paper/scripts/audit-effects.py
python3 paper/scripts/audit-observations.py
python3 paper/scripts/audit-observations.py --series instantiation
python3 paper/scripts/audit-observations.py --series footprints
bash paper/build-popl.sh
```

要重做实验，按[驱动生成步骤](main-study.md#复跑)准备 `$QCP` 和 `$FE` 两个入口清单，按[配对步骤](../benchmark/comparison/effects/README.md)准备独立的 CN 原始运行记录及其诊断分支。`$OLD` 和 `$OLD_ALL` 分别指上轮保留原始报告的主实验目录与 CN 配对目录。`$EXE` 和 `$RUNTIME` 分别指当前平台的执行器、QCIP 运行目录。各结果目录需使用新路径。

```sh
b=tools/benchmark
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series footprints --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" \
  --jobs 2 --memory-scope caller
python3 - "$QCP" "$DATA" <<'PYTHON'
import json, sys
from pathlib import Path
from tools.benchmark.automation import timeout_targets

qcp, data = map(Path, sys.argv[1:])
targets = timeout_targets(data / "paper/evidence/footprints-reverse.csv")
tasks = {k[1] for k in targets if k[0] == "qcp"}
rows = [r for r in json.loads(qcp.read_text()) if str(r["id"]) in tasks]
(data / "serial-input.json").write_text(json.dumps(rows))
PYTHON
python3 "$b/main_study.py" "$DATA/serial" --qcp "$DATA/serial-input.json" \
  --without-hints --callback-fallback --workers 1 --binary "$EXE" --runtime "$RUNTIME"
python3 "$b/automation.py" "$NEW" "$DATA" --repeat "$DATA/serial"
python3 "$b/depth_study.py" "$DATA/depth" --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/depth/depth.json" "$DATA/paper/evidence/footprints-depth.json"
python3 "$b/word_controls.py" "$NEW" "$DATA/controls"
cp "$DATA/controls/words.json" "$DATA/paper/evidence/footprints-words.json"
python3 "$b/owned_evidence.py" "$OLD_ALL" "$ALL" "$DATA/paper/evidence/footprints-owned.json"
python3 "$b/definition_reuse.py" "$NEW" "$DATA/paper/evidence/footprints-definitions.json"
python3 "$b/effect_reuse.py" "$DATA/paper/evidence/footprints-sample.json" --repeats 2 --sample-per-suite 3 \
  --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
python3 "$b/effect_reuse.py" "$DATA/paper/evidence/footprints-reuse.json" --repeats 2 --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" \
  --tasks fe/p090_next_smallest fe/p013_greatest_common_divisor
```

加载 CN 配套环境后，在 `$CN` 下使用 `fe` 和 `primary` 两个实验目录。`$FORMAL_EVAL` 指向固定的 FormalEval 检出，`$RECEIPT` 是 CN 工具链构建记录。

```sh
tables="$DATA/benchmark/comparison/footprints"
mkdir -p "$tables"
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series footprints --data "$DATA"
```
