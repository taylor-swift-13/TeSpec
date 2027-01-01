# 从外部调用效果到双路自动判定

[全部 C 入口](../paper/evidence/joins-c-main.csv) · [398 条 QCP](../regression/qcp-398/joins.csv) · [147 题 FormalEval](../benchmark/formaleval/joins.csv) · [实验汇总](../paper/evidence/joins.json) · [论文](../paper/popl.pdf)

**在固定时间内，让尽可能多的 C 输入获得完整的双路判定。** 本版沿用[上一版](cuts.md)的输入和预算，首轮新判定 3 个、丢失 1 个，净增 2 个。未决从 89 降至 87，按成本选择循环加深后从 83 降至 81。两版均有 5 个输入不满足前件。整批首轮墙钟增加 9.90%。局部的证明复用节省了时间，全量跑批每分钟得到的判定数下降。

最初因外部调用无法具体化而中断的 169 个输入来自 71 道 FormalEval 题，两版都已全部双路通过。这 169 个输入中的 435 次调用按所需证明归类，322 次局部闭合，43 次借用不变资源，3 次需要入口证明，另 67 次需要后件守卫。在最后一组中，16 次还要借用资源，6 次还要做入口证明。

## 固定输入对比

表格按 `PASS / FAIL / INVALID / UNKNOWN` 排列。出口要求 inline 有返回结果、终态内存且外部调用效果已获确认。到达出口后，仍可能有客户端义务未闭合。

| 语料 | 版本 | 出口 | inline | modular | 联合首轮 | 联合加深后 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| QCP | 上版 | 373 | 350 / 6 / 0 / 42 | 336 / 5 / 0 / 57 | 331 / 7 / 0 / 60 | 331 / 7 / 0 / 60 |
| QCP | 本版 | 373 | 348 / 6 / 0 / 44 | 337 / 5 / 0 / 56 | 333 / 7 / 0 / 58 | 333 / 7 / 0 / 58 |
| FormalEval | 上版 | 334 | 334 / 0 / 5 / 28 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 339 / 0 / 5 / 23 |
| FormalEval | 本版 | 333 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 339 / 0 / 5 / 23 |
| 合计 | 上版 | 707 | 684 / 6 / 5 / 70 | 669 / 5 / 5 / 86 | 664 / 7 / 5 / 89 | 670 / 7 / 5 / 83 |
| 合计 | 本版 | 706 | 681 / 6 / 5 / 73 | 670 / 5 / 5 / 85 | 666 / 7 / 5 / 87 | 672 / 7 / 5 / 81 |

对 765 个输入逐一核对，两版的源码、C 驱动和入口摘要都相同。两轮都完成的 706 个执行，返回值及终态内存全部相同。首轮 87 个未决输入里，33 个已经到达出口。69 个两路都未决，14 个只剩 modular，4 个只剩 inline。FormalEval 中所有示例都有规约判定的题目两轮均为首轮 130 道、加深后 134 道。若把无效示例也视为已分类，两种预算下都再增加 2 题。

- QCP 16 和 122 的 modular 已通过，inline 现在能验证带剩余堆的局部不变式。在 QCP 612 上，inline 已通过，modular 通过共享逻辑见证验证了四条堆蕴涵。实现中的规则按命题结构选择。
- QCP 588 的 inline 重新未决，modular 仍通过。另有 QCP 37、40、480 和 FormalEval 的 p112 L13 丢失了单路通过，另一条分支原本也未决。p112 L13 失去了完整出口确认。另行串行重跑 37、40 后，两者的 inline 都通过，modular 仍缺读取权限。对相同标识下重新未决的全部 6 条原始 VC 做串行重放，6 条均获证明。588 和 p112 L13 两路通过，480 仍有 modular 义务。重放结果只用于评估稳定性，主表始终保留首轮判定。

## 从一份 C 输入到两路判定

优化的单位是一个完整输入。固定 C `main`，只捕获一次实参、指针别名、对象边界和已初始化的字节。两路都从这个入口开始，所有原始 VC 保留各自的证明状态。只有两路都通过才记 `PASS`。一条有效反证就可以给出 `FAIL`。`INVALID` 表示已排除要求的入口，不能当成规约失败。执行或证明不完整时保留 `UNKNOWN`。本文的判定率是 `(PASS + FAIL) / 全部输入`，不计 ITP。

**先确定调用者能区分什么。** 有函数体时，inline 执行被调函数，逐轮检查实际到达的循环头，包括被调函数内部的循环头。普通断言只在 modular 中检查。modular 用被调函数的规约继续，检查断言和循环归纳义务。只有声明时，inline 需要为当前调用找出一个合法结果，modular 需要覆盖规约允许的全部相关结果。例如，后续程序只分辨返回值是否为空时，可以证明所有可能结果对这个分支的取值一致。若调用者再解引用返回值，就还要保留对象身份和访问权限。

**让堆决定隐藏模型的取值。** 对形如 `H ⊢ ∃ w, A(w) ∧ B(w) ∧ R(w)` 的目标，先用整个空间部分 `R(w)` 与 `H` 统一。固定同一组见证后，证明 `A(w)`，再把它用于证明 `B(w)`。例如，已知某个符号序列是常值序列的排列，就可以推出它的所有合法元素相等。排除两个元素之间的严格大小关系前，必须分别证明两个下标都在界内。[正负例](../tests/test_auto_spatial_folding.py)包括非单值排列、越界下标、错误地址和假的纯条件。

**局部不变式允许留下未提到的资源。** 设当前状态包含数组和一个正在增长的区段。不变式可能只描述该区段。每一轮要验证存在一个满足注解的子堆，子堆内所有资源仍须分离。若执行器不能预先算出余下的堆，就把命题 `H ⊢ ⊤ ∗ Q` 交给 QCP 的证明过程。原始证明义务保留 `Q` 的全部约束。未知的剩余堆只出现在这次检查里，执行从原状态继续。完整注解和返回后件仍要求精确匹配。见[语义证明](../paper/theory/ObservationFrames.v)和[同一 C main 下的局部与完整注解](../tests/test_driver_binding.py)。

**区分两种复用。** 证明一个目标需要匹配原始命题、绑定、布局和证明上下文。复用已编译的定义只需要两次编译到当前模块为止拥有相同的环境。后续模块可以不同，但不能提前授权导入。复用键包括编译器、运行库、预加载对象、当前模块名和源码、按序排列的前驱源码和对象摘要。并发构建运行库的请求仍走整组检查。[测试](../tests/test_dependency_reuse.py)还检查了同名异义、不同编译环境和未授权的后续导入。

## 余下的 81 个输入

按成本加深后，将每个未决输入归入一组。同一个输入缺少绑定和调用权限时归入绑定组。只剩原始 VC 要求两路都没有其他阻碍。详见[逐路状态](../paper/evidence/joins-c-main.csv)、[原始失败位置](../benchmark/formaleval/joins.csv)和[证明记录](../paper/evidence/joins-automation.json)。

| 仍需解决的问题 | QCP | FormalEval | 合计 |
| --- | ---: | ---: | ---: |
| 只剩原始 VC | 23 | 1 | 24 |
| 调用规约或注解需要绑定 | 15 | 0 | 15 |
| 无法确认合法入口 | 3 | 11 | 14 |
| 缺少读取权限，部分还需证明 VC | 8 | 0 | 8 |
| 循环深度不足 | 0 | 6 | 6 |
| 没有候选或候选被拒绝 | 4 | 2 | 6 |
| 回调缺规约或返回类型不支持 | 4 | 0 | 4 |
| 外部调用的纯关系和堆未能同时匹配 | 0 | 3 | 3 |
| 一路仍需证明，另一路在证明后超时 | 1 | 0 | 1 |
| 合计 | 58 | 23 | 81 |

[正向核对](../paper/evidence/joins-vcs.csv)中，7 条旧目标按相同标识得到证明，355 条仍未决，34 条目标或上下文有变化，32 条失去直接对应。[反向核对](../paper/evidence/joins-reverse.csv)中，6 条原先通过的目标重新未决，另有 32 条发生变化。目标消失、执行中止和证明成功分开统计。

## 怎样提高自动判定率

先固定输入、预算和判定标准。对每次提交，主指标是相同 C 入口中两路联合给出结论的数量，同时列出新增判定、丢失的判定、反证、无效入口和耗时。题目含多个示例时，再核对整题完成数。错误判定单列。一个优化若只改变了未决原因，就记录它推进到哪一步。

### 哪些证明能力值得优先做

对每个输入，把 inline 与 modular 尚未解决的原始 VC 合在一起。只看两路报告中唯一阻碍是证明的输入，记其所需的 VC 种类集合为 S。对拟支持的一组种类 K，统计有多少输入满足 S ⊆ K。这个数给出其他条件固定时，仅靠证明这些种类最多能增加多少次通过。若一个反例可以直接给出失败，它就无需等待其余 VC。缺少原始目标映射的输入不计入这个上界。[计算程序](../tools/benchmark/automation.py)枚举至多三类的组合，审计时从两路报告逐项重算。

只剩证明的 24 个输入共缺 362 条 VC，其中堆蕴涵占 312 条。若所有堆蕴涵都能证明，最多新增 3 次通过。若连返回条件也能证明，上界升至 10 次。加上局部求解留下的条件，上界升至 17 次。其余输入还涉及安全条件或注解间的蕴涵。单看某一种 VC 的出现频率会高估实际收益。

这 362 条中，209 条在批量证明后仍有未闭合的目标，89 条没有获调度，40 条超时，23 条无适用规则，1 条只有诊断。**即便把 129 条超时或未调度的 VC 全部证明，也不能单独新增一次通过。** 每个受影响的输入都还卡在其他已尝试但未证明的目标上。一个输入占 123 条 VC。另有 6 个输入各剩 5 条以内，共 21 条。

### 下一步的顺序

1. **把调用入口、局部注解与返回共用的逻辑见证串起来。** 先在同一调用点收集原始 QCP 目标。用地址、类型和已知值排除不可能的资源归属，再以分离约束和纯条件传播同一组绑定。能恢复的候选交回原始 VC 核验。区分同一量词的多次出现与两个作用域中同名的变量。前者共享，后者分别求解。先测只缺少数目标的输入，记录哪些整次调用得到结论。
2. **让后续程序决定外部调用需要多精细的结果。** 从下一次条件判断、读写或后件向前收集实际使用的观测量。若不同的结果对它们等价，只证明这些观测量的覆盖。若存在可区分的结果，就让 modular 分支检查所有相关情况。只找到一个合法效果足够继续一次 inline 执行，仍不足以证明 modular 通过。
3. **按整次输入分配证明时间。** 先运行成本较低的反证与确定性匹配，之后按一次重试可能新增的完整判定数除以实测增量耗时排序。单独测量共享依赖、重新编译与求解成本，按未见过的项目验证排序。对只有声明而缺少逻辑解释的情况，尝试构造两个使同一命题真值相反的解释。若两者都符合已知假设，就报告缺失的假设和见证，保留原始 VC 供 ITP 接手。[解释依赖实验](../paper/evidence/joins-extern-sensitivity.json)中，18 个可探测的未决目标已有 2 个这样的例子。

### 三个仍未通过的关系调用

[独立投影实验](../paper/evidence/joins-projection.json)从两路执行器报告中的 `unresolved_call_permission` 出发。联合报告若只能确定执行未完成，也保留原始错误码。审计逐路核对完整清单，11 个分支中 6 个闭合了纯逻辑投影，另 5 个没有得到候选。

从调用前后的同一关系识别不变列和变化列。按类型对齐已知列，通过键找出其余列的候选值，整行置换，保留重复项的次数。不同键值对应同一数据时也保留其位置。每个键唯一确定一行时，键的任一置换可以提升为整行置换。一个键有多个可选值时，这个方法可能漏解，见[证明与反例](../paper/theory/JoinedColumns.v)。实验限制为 32 行、16 列、4096 个搜索节点和 256 个候选。

三次输入各有 1、2、24 个候选，Rocq 分别选择第 1、1、12 个，再单独核验每个选择对应的 3 条入口和 5 条出口纯条件。9 个扰动命题均获反证。相同输入的两路只计一次。发布的类型和绑定可以重建搜索顺序、所选命题和扰动脚本。重新调用内核还需要原始证明上下文。

这三次输入都来自 `p149`。比较器、容量、所有者的抽象视图以及调用者保留的帧仍需一起验证。主表保留三次 `UNKNOWN`。选择一个合法排列也不能直接给出 modular 的全称保证。

## 运行时间与复用

主实验在同一台 Apple M5 Pro 上使用三个工作进程。首轮墙钟从 1,916.29 秒增至 2,105.97 秒，含子进程的 CPU 时间从 6,095.40 秒增至 6,528.17 秒。按首轮墙钟计算，每分钟能判定的输入从 21.01 个降至 19.17 个。再把每个作业的用时只计一次，QCP 作业累计从 2,634.49 秒升至 2,742.86 秒，FormalEval 从 3,014.29 秒升至 3,463.98 秒。约 81% 的累计增量来自 FormalEval。不同作业可以并行，这些数不能与整批墙钟相加。测量期间有其他实验并发，这两次全量跑批不能隔离单项优化的影响。

计时覆盖 761 个直接 C 捕获和 4 个数值回调入口。为核对全部 C 输入，[另外运行 4 个回调 C 驱动](../paper/evidence/joins-callbacks.json)，用这些结果替换相应的数值入口。两种表示均未决。回调补跑和以下分项实验不计入首轮耗时。测试不提供归档的逻辑值和类型，保留输入原有的六份外部函数体。

[循环上限实验](../paper/evidence/joins-depth.json)把触及 64 轮限制的 12 个输入统一加深到 2,048 轮，6 个通过、4 个超时、2 个无法确认入口重放，累计 543.04 秒。[按成本加深](../paper/evidence/joins-scheduled.json)要求每路已通过或在 30/32 秒以内耗尽初始轮数，选中 6 个输入，均通过，累计 56.58 秒。[公开命令复核](../paper/evidence/joins-cli.json)重新执行 `run --main`，选择和判定都一致。

[定义加载](../paper/evidence/joins-definitions.json)重放 1,474 次请求，缓存将解析次数从 1,386 降至 175，墙钟节省约 0.20 秒。[入口证明](../paper/evidence/joins-admissions.json)用 398 次编译服务 796 次请求。入口之后的[编译记录](../paper/evidence/joins-requests.json)中，852 次原始证明请求复用了 113 次，326 次目标转换复用了 71 次。

[入口之后的复用](../paper/evidence/joins-cost.json)仅切换双路之间的证明共享。在上版两路各有一条内核证明的通过作业中，各语料按作业名的 SHA-256 排序取前三个，共 11 个输入。每轮新建进程，按关、开、开、关的顺序执行。每次少编译 6 份证明和 4 次目标转换，补回重复请求后全部 48 份输入和编译结果对应。墙钟中位数从 111.89 秒降到 89.14 秒，CPU 中位数从 113.43 秒降到 95.51 秒。

[依赖前缀复用](../paper/evidence/joins-prefix.json)单独切换有序前缀缓存。对入口只有一个证明根且依赖中至少有两个本地模块、运行库已经编译好的作业，在每种依赖集合中只保留一个。按运行库和第一个模块分组，从最大的两组各取 4 个作业，选择顺序由作业名的 SHA-256 决定。按关、开、开、关启动四个独立进程。两次都从 30 次编译降到 22 次，墙钟中位数从 16.36 秒降至 12.83 秒，CPU 中位数从 15.94 秒降至 12.54 秒。逐个检查编译输入、输出摘要和入口证明。两组分项实验都选择有机会复用的作业，不能据此估算整体加速比。

一次中间版本的全量试跑在创建 Z3 求解器时触发内部断言，未完成的试跑没有计入结果。当时正在处理的三个输入在中间版和最终版分组重跑都通过，异常原因未确定。最终版独立启动并完成全部 545 个作业。

## 与 Fulminate 对照

[FormalEval 逐条对照](../benchmark/comparison/joins/formaleval.csv)复用已保存的 Fulminate 原生运行、负控和补充配置记录，本轮重跑 TeSpec。相同代码要求去掉注解、空白和预处理指令后，函数签名、主体和局部辅助定义的 C 记号一致。两种规约的数学语义仍可能不同。

| 匹配条件 | 输入 | 原生判定 | 补充配置判定 | TeSpec 首轮判定 | 首轮无效 | 首轮未决 | 加深后判定 | 加深后未决 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 有两种规约 | 273 | 80 | 150 | 263 | 5 | 5 | 265 | 3 |
| 相同代码 | 209 | 47 | 111 | 201 | 4 | 4 | 202 | 3 |

相同代码的 209 个输入中，原生 Fulminate 有 160 次构建失败、2 次异常退出。双方首轮都有判定的 46 个结论全部一致，加深后 47 个全部一致。只看原生能够启动的 49 次，Fulminate 各阶段合计 28.5 秒，TeSpec 对应的 20 个作业合计 258.70 秒，包含两路执行和证明。构建失败和逻辑未决属于不同环节，不能用两者的差额衡量逻辑表达能力。

[链接记录](../benchmark/comparison/joins/links.csv)中，原生链接缺分配函数的 25 次调用都通过了双路检查。补充配置有 17 次明确缺排序函数，TeSpec 根据关系和资源规约完成判定。这里的优势是能够在函数没有可链接实现时证明后继所需的性质。字符串排序的 3 个输入则需要尚未闭合的堆关系。

### 45 组 CN–QCP 对照

[1,505 对结果](../benchmark/comparison/joins/legacy.csv)与上一版逐行一致。45 组中有 44 组满足配对条件，共 1,493 次不同的 QCP 调用。TeSpec 有 1,086 个通过、390 个失败、29 个执行安全诊断。双进程耗时从 1,156.72 秒增至 1,232.73 秒。将注解移植到在用 CN 工具链后，Fulminate 有 1,093 个通过、412 个失败。双方都有规约判定的 1,476 对全部一致。

[安全复查](../benchmark/comparison/joins/legacy.json)中，UBSan 复现 9 次有符号整数溢出和 1 次空指针读取。静态分析识别了一个未初始化读取，涉及 3 对。另有 16 对的首个动作是 14 次读取和 2 次写入。指针指向调用者保留的活单元，前件 `emp` 给被调方空堆。一个类型化存储至少覆盖其首字节。空堆与调用者保留的堆分离，因而无法提供访问权限。见[形式化证明](../paper/theory/FramedAccess.v)。

[变更前后件的对照](../benchmark/comparison/joins/access.json)要求首个动作是无条件解引用实参，两路同一位置、同一访问类型，捕获的帧确实提供该单元。16 对只还原原始前件时都报告后件失败，两者一起还原则全部通过。这个实验确定了访问权限缺失，仍保留原始 29 个诊断，未将任一项补记为规约失败。

移植版在这里有更多规约判定。原生 CN 在 1,505 对中有 372 次能启动，282 次还满足相同代码条件。这 282 对中，双方给出规约判定的 259 对有 256 对一致，3 对涉及无符号回绕。补入模 `2^32` 的整数语义后可消除差异。两个比较中，注解是否移植会影响能否运行，算术和所有权语义会影响判定，均需要单独报告。

## 复核与重跑

在仓库根目录运行以下命令。前两项从发布的证据重算实验统计及论文两张主表。最后一项重新检查形式化证明和 PDF。

```sh
python3 paper/scripts/audit-observations.py --series joins
python3 paper/scripts/check-call-tables.py
bash paper/build-popl.sh
```

从 C 重新生成原始报告时，[输入清单和实验环境](streams.md#复核与重跑)与[上一轮](cuts.md#复核与重跑)相同。`$OLD` 是上一轮的原始报告目录，`$OLD.log` 为当时的计时日志。`$NEW`、`$DATA` 和 `$ALL` 使用新目录。`$CN` 保存 Fulminate 原始执行及负控，`$FORMAL_EVAL` 为题库根目录。启用与原始报告相同的 Fulminate 工具环境。原始报告需要保留驱动、编译依赖及证明脚本。请使用可信的本地报告。`OLD` 对应 `cuts` 的全量运行。重试和解释依赖实验单独保存，不修改主实验的报告。

```sh
set -eu
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
b=tools/benchmark
ev="$DATA/paper/evidence"
tables="$DATA/benchmark/comparison/joins"
mkdir -p "$ev" "$tables"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series joins --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series joins "$OLD" "$NEW" "$DATA"
done
python3 - "$ev/joins-reverse.csv" "$QCP" "$FE" "$DATA" <<'PYDATA'
import json, sys
from pathlib import Path
from tools.benchmark.automation import reopened_targets
ledger, qcp, fe, out = map(Path, sys.argv[1:])
targets = {k[:2] for k in reopened_targets(ledger)}
for suite, manifest, field in (("qcp", qcp, "id"), ("fe", fe, "task")):
    rows = [r for r in json.loads(manifest.read_bytes()) if (suite, str(r[field])) in targets]
    (out / (suite + "-repeat.json")).write_text(json.dumps(rows))
PYDATA
if [ "$(cat "$DATA/qcp-repeat.json" "$DATA/fe-repeat.json")" != '[][]' ]; then
  python3 "$b/main_study.py" "$DATA/repeat" --qcp "$DATA/qcp-repeat.json" \
    --fe "$DATA/fe-repeat.json" --without-hints --callback-fallback \
    --workers 1 --binary "$EXE" --runtime "$RUNTIME"
  python3 "$b/automation.py" "$NEW" "$DATA" --series joins --repeat "$DATA/repeat"
else
  python3 "$b/automation.py" "$NEW" "$DATA" --series joins
fi
python3 "$b/prefix_replay.py" "$NEW" "$ev/joins-prefix.json"
python3 "$b/paired_admissions.py" "$NEW" "$ev/joins-admissions.json"
python3 "$b/binding_evidence.py" "$NEW" "$DATA" --series joins
python3 "$b/paired_requests.py" "$NEW" "$ev/joins-requests.json"
python3 "$b/extern_sensitivity.py" "$NEW" "$ev/joins-reverse.csv" "$ev/joins-extern-sensitivity.json"
python3 "$b/effect_reuse.py" "$ev/joins-cost.json" --qcp "$QCP" --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" --paired-requests --proof-ms 20000 \
  --tasks fe/p100_make_a_pile fe/p121_solutions fe/p124_valid_date qcp/479 qcp/469 qcp/769
python3 "$b/definition_reuse.py" "$NEW" "$ev/joins-definitions.json"
python3 "$b/ground_rejections.py" "$NEW" "$ev/joins-rejections.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/joins-callbacks.json"
for trial in scheduled depth; do
  flag=
  if [ "$trial" = scheduled ]; then flag=--fit-timeout; fi
  python3 "$b/depth_study.py" "$DATA/$trial" --retry-from "$NEW" --qcp "$QCP" \
    --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" $flag
  cp "$DATA/$trial/depth.json" "$ev/joins-$trial.json"
done
python3 "$b/cli_depth.py" "$NEW" "$ev/joins-depth.json" "$DATA/cli"
cp "$DATA/cli/cli.json" "$ev/joins-cli.json"
python3 "$b/driver_panel.py" --data "$DATA" --series joins
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 "$b/closed_projection.py" "$NEW" "$ev/joins-projection.json"
python3 "$b/access_audit.py" "$ALL" --panel "$tables/legacy.csv" \
  --controls "$DATA/controls" --output "$tables/access.json"
python3 paper/scripts/audit-observations.py --series joins --data "$DATA"
python3 paper/scripts/check-call-tables.py --data "$DATA"
```
