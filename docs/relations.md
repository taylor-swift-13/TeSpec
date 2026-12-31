# 哪些具体执行可以由 Auto 判定

[论文](../paper/popl.pdf) · [主实验](../paper/evidence/relations.json) · [QCP 逐项记录](../regression/qcp-398/relations.csv) · [FormalEval 逐项记录](../benchmark/formaleval/relations.csv) · [上轮基线](footprints.md)

**在相同的 765 个输入上，Auto 给出联合判定的数量从 559 增到 602，覆盖率从 73.1% 升到 78.7%。** 44 个未决输入转为通过，1 个通过转为未决。原有 7 个失败全部保留。没有新确认的规约失败。输入测试只能说明这些调用上的结果。

## 实验口径

398 条 QCP 规约各有一个固定输入。394 条由 C `main` 驱动，包含 6 个原有的外部实现。另 4 条的函数指针只有数值地址，缺少可调用符号，保留原绑定单列。它们是 1035、1049、1050、1077，均未决，其中 1050 的 modular 未运行。FormalEval 的 147 题提供 367 次 C 调用。全部 761 次 C 捕获成功，作业错误为零。只计 C 驱动时，联合判定为 602/761，未决 159。每个示例都得到判定的 FormalEval 题目从 97 增至 109。

两路在同一可见入口上运行，不提供归档中的逻辑值或类型提示。通过要求入口一致、inline 完整退出并且两路通过。一路已确认的反例可以决定联合失败。具体退出要有返回值、终态和所有外部效果的合法性证据。Auto 可自动构造证明并提交 Rocq 内核。本表不含任何后续 ITP 补证或串行复测结果。

表格各格为通过 / 失败 / 未决。外部调用子集按最初被外部声明阻断的情况预先固定，已包含在 FormalEval 中。每一列独立计数，QCP 的 modular 列另有上面那条未运行的输入。

| 语料与版本 | 完整退出 | inline | modular | 联合 |
| --- | ---: | ---: | ---: | ---: |
| QCP 398，最初 | 347 | 298 / 6 / 94 | 312 / 5 / 80 | 284 / 7 / 107 |
| QCP 398，单元匹配 | 351 | 299 / 6 / 93 | 313 / 5 / 79 | 285 / 7 / 106 |
| QCP 398，绑定 | 352 | 312 / 6 / 80 | 313 / 5 / 79 | 290 / 7 / 101 |
| QCP 398，上轮 | 352 | 312 / 6 / 80 | 313 / 5 / 79 | 290 / 7 / 101 |
| QCP 398，本轮 | 360 | 329 / 6 / 63 | 320 / 5 / 72 | 304 / 7 / 87 |
| FormalEval 367，最初 | 128 | 127 / 0 / 240 | 245 / 0 / 122 | 126 / 0 / 241 |
| FormalEval 367，单元匹配 | 291 | 255 / 0 / 112 | 249 / 0 / 118 | 243 / 0 / 124 |
| FormalEval 367，绑定 | 291 | 272 / 0 / 95 | 267 / 0 / 100 | 262 / 0 / 105 |
| FormalEval 367，上轮 | 301 | 282 / 0 / 85 | 267 / 0 / 100 | 262 / 0 / 105 |
| FormalEval 367，本轮 | 318 | 308 / 0 / 59 | 292 / 0 / 75 | 291 / 0 / 76 |
| 外部调用子集 169，最初 | 0 | 0 / 0 / 169 | 117 / 0 / 52 | 0 / 0 / 169 |
| 外部调用子集 169，单元匹配 | 162 | 127 / 0 / 42 | 121 / 0 / 48 | 116 / 0 / 53 |
| 外部调用子集 169，绑定 | 162 | 144 / 0 / 25 | 139 / 0 / 30 | 135 / 0 / 34 |
| 外部调用子集 169，上轮 | 169 | 151 / 0 / 18 | 139 / 0 / 30 | 135 / 0 / 34 |
| 外部调用子集 169，本轮 | 169 | 159 / 0 / 10 | 147 / 0 / 22 | 146 / 0 / 23 |

[新增执行核对](../paper/evidence/relations-entries.json)显示，原有的 653 次完整退出，返回值与终态全部一致。新增 25 次完整执行的来源如下。23 次的入口经 Rocq 内核核验，2 次由原生执行器直接确认。所有新增执行都通过 inline，24 次双路通过。另有 20 次新通过来自原本已经能执行的输入。

| 新增执行的入口证据 | 输入数 |
| --- | ---: |
| 同一特化源码和原始目标，编译确认推断 `With` 时的导入作用域 | 17 |
| 从可见函数类型提出闭合项 | 3 |
| 从已捕获的单元提出标量值 | 2 |
| 第二端点指向首个排除的单元 | 2 |
| 从具名全局字段读取 | 1 |

## 169 个外部调用输入

上轮已全部退出。本轮仍然是 169 个退出，435 次动态外部调用没有遗留未证的效果条件。其中 322 次局部确定，43 次复用原资源，3 次另外证明入口，45 次证明纯后置条件，22 次同时核验输入资源和结果。inline 通过从 151 增至 159，modular 从 139 增至 147，联合从 135 增至 146。12 次新通过，1 次因超时退回未决。

23 个联合未决中，13 个只通过 inline，1 个只通过 modular，9 个两路均未通过。22 个 modular 未决中，16 个在入口证明成功后执行超时，另 6 个产生 421 个未决查询，其中 402 个集中在 3 个输入。此处再给外部函数填写一个输出不能解决客户端对所有允许结果的证明。

[候选扰动](../paper/evidence/relations-words.json)覆盖 6 个输入。11 轮产生 19 个列表候选，路径上的 34 个后置守卫均有证据。每个输入在最后一次出现非空列表的轮次只改动其中一个整数。六次均尝试了改动值，全部因守卫未证而没有确认退出。

## 从固定的调用恢复逻辑入口

`main` 运行到目标调用，捕获实参、对象地址、类型和初始化状态。两路都从这里开始。inline 展开有函数体的调用，检查每个实际经过的循环头，忽略普通 assertion。modular 使用调用规约，检查断言和不变式的归纳条件。有声明而无实现时，inline 必须给出一次合法效果，包括从调用者取得的资源、返回值和交还的资源。modular 必须覆盖允许的效果。见[外部调用检查规则](auto.md#只有声明的外部调用)。

同一份内存可能对应不同的逻辑解释。现在先收集有类型的读取，再按固定顺序提议 `With` 的值。第二个端点可能在段内，也可能是段外的第一个地址。对单个没有确定来源的整数，若捕获到的整数和指针值至多四种，可以依次尝试。具名全局字段保留原地址。透明函数类型的结果若有唯一零元构造子，可以提议恒取该构造子的闭合函数。上述步骤不修改 C 实参、内存和用户指定的绑定。

入口采用第一组通过 `Require` 和堆核验的绑定。即使后面 `Ensure` 失败，也不再换一组。提议失败只说明这次尝试没有建立入口。推断 `With` 时，独立的显式导入仍可提供名字解析顺序，原目标的编译结果必须确认所选模块。自动生成 C 输入或类型参数时不能使用这条规则。

## 哪些证明可以共享

设一次外部调用的合法结果为 `R(x)`，客户端只观察 `π(x)`。能对所有后续检查把该观察替换为 `b`，当且仅当每个合法结果都满足 `π(x) = b`。要把一个结果用于具体执行，还需证明至少有一个合法结果。若只想排除某条分支，则证明关系和该分支条件不相容即可。每次应用都要从原始假设推出关于**同一个结果**的关系与条件。不同调用即使函数名和实参都相同，也不能默认返回同一值。

[形式化证明](../paper/theory/BranchProjection.v)覆盖投影替换的充分必要条件、精确有限覆盖下的判定，以及共享排除证明后原始 VC 的覆盖。最小性只讨论同一证明批次内、固定排除证明及适用位置后，还需直接证明多少个不同的根。每个多根 VC 必须有完整的根清单。Rocq 检查的是解析后的逻辑规则和提交给内核的具体证明。C 语义、布局和 VC 生成由 QCP 提供。

[消融实验](../paper/evidence/relations-projection.json)固定上轮返回和部分蕴涵检查中所有可提出共享排除式的未决批次。6 批共 224 个根，来自 3 题的 4 个输入。74 条候选排除式覆盖 220 个根上的 1,414 个候选应用位置。按关、开、开、关的顺序运行，每次清空编译依赖缓存，每批限时 20 秒。关闭共享时没有一批通过。开启时两批各 16 个根在两次重复中都通过。其余四批分别有 32 或 64 个根，192 个根都仍然超时。六批累计耗时均值从 120.24 秒降至 108.23 秒，包含超时成本。

[拆批实验](../paper/evidence/relations-split.json)把相同目标按原顺序每 8 个一组。总预算从 120 秒增至 560 秒，实际用时 528.51 秒。48 个根核验通过。新增的 16 个都在同一批部分蕴涵中，该批还剩 16 个，完成的原批次仍是原来的两批。192 个疑难根来自同一任务的两个输入。

[仅编译对照](../paper/evidence/relations-load.json)对每份原始目标文件运行 3 次，交替顺逆序，关闭已编译依赖的复用，不附加证明脚本。两个困难输入分别生成 536 和 1,078 个 VC，源码约 3.29 MB 和 6.96 MB，编译耗时中位数 12.68 和 23.61 秒。另两份文件仅需 5.75 和 6.47 秒。这解释了为什么继续拆批收益有限。每批重读同一份目标文件，最大的文件单独编译已经超过证明时限。编译对照没有给任何目标签发证明。

## 下一步优先解决什么

[未决记录](../paper/evidence/relations-automation.json)按每个输入还缺的证据统计，避免同一个输入产生的大量 VC 支配整体判断。163 个联合未决中，76 个已完成具体执行，87 个还没有完整退出。后者包含保留在总数中的 4 个数值绑定。

| 还需补齐的检查 | 输入数 |
| --- | ---: |
| inline 通过，modular 未决 | 41 |
| modular 通过，inline 未决 | 17 |
| 两路都未决 | 104 |
| inline 未决，modular 未运行 | 1 |

1. **按整份原始目标复用编译结果。** 已经有一路通过的 58 个输入中，35 个仅剩另一路报告的证明义务。优先让同一个原始目标文件、依赖闭包、布局和编译选项共享一次检查环境，在该环境内分别核验每个根。不同逻辑绑定、返回值或终态不能直接复用结论。调度时统计还能完成多少条规约，同时记录证明耗时。
2. **区分入口失败与执行超时。** 另有 12 个单路通过的输入，另一边已经证明入口，在执行时超时。其余 11 个涉及绑定、权限、调用者保留的堆和返回类型。[提高展开上限的实验](../paper/evidence/relations-depth.json)预先选取较早版本耗尽展开上限的 12 个输入，将 64 统一提高到 2,048，保留 30 秒执行时限。4 个通过，8 个在入口证明后两路都超时。应优先复用分支条件和循环前缀，单独测量可节省的执行工作。
3. **按首次缺失的观测定位剩余入口。** 87 个没有完整退出的输入中，27 个报告入口未建立，15 个没有候选，12 个触及循环展开限制，10 个调用绑定未确定，9 个注解含未绑定变量，8 个执行不完整，3 个候选被拒绝，3 个函数指针规约未解析。应把缺失的类型、可读单元、作用域或回调符号直接报告给使用者。无法从现有观测推出值时仍保留原义务。

[正向清单](../paper/evidence/relations-vcs.csv)逐项对齐上轮 1,154 个未决 Auto 查询，要求原目标文件、根、依赖、布局、逻辑绑定和查询一致。1,137 个可直接对比，195 个获得内核证明，分布在 35 个输入，含 157 个蕴涵和 38 个返回义务。其中 145 个上轮超时。17 个发生变化的查询未记为解决。

[反向清单](../paper/evidence/relations-reverse.csv)记录当前 964 个未决查询。其中 942 个此前也未决，17 个改变了上下文，3 个来自新建立的执行，2 个上轮已证明、本轮超时。按相同预算串行重跑涉及的两个完整作业，`p101_words_string/L10` 恢复双路通过。QCP 579 的原始义务仍未解决，两轮联合均未决。串行结果只用于解释波动。

## 运行效率

主实验在 Apple M5 Pro、24 GB 内存上用 3 个工作进程，计入驱动捕获，允许两路并发。每次 SMT 查询上限 2 秒，原始证明按组共享 20 秒。两轮都与其他实验共享主机。墙钟时间从 2,054.23 秒增至 2,211.51 秒，增长 7.7%。QCP 作业累计从 2,360.63 秒增至 2,529.94 秒，FormalEval 从 3,683.58 秒增至 3,993.67 秒。把未决任务的成本也计算在内，FormalEval 平均每个联合判定的作业耗时从 14.06 秒降至 13.72 秒。

- [分支工作量](../paper/evidence/relations-queries.json)仅比较每路最后一次原生执行，要求去掉计数器后的完整原生报告和原始目标摘要一致。1,522 路中有 1,437 路满足条件。纯分支查询从 113,021 降至 78,855，转交 SMT 的查询从 35,090 降至 22,922。965 路查询减少，472 路不变。
- [定义加载](../paper/evidence/relations-definitions.json)对同一组 1,440 个请求检查解析环境、可见性及拒绝原因。32 项缓存把解析次数从 1,330 降至 171。两次运行的耗时中位数从 3.65 秒降至 3.35 秒。
- [编译依赖复用](../paper/evidence/relations-sample.json)从两个语料库各按摘要顺序选 3 个作业，共 11 个输入。20 秒的预跑在关闭共享时有入口超时，未用于估计收益。独立计时对两种配置都给每组证明 60 秒，按关、开、开、关顺序使用新进程。四次的输入、退出、逐 VC 判定、目标与证明脚本摘要、编译结果均一致。原始目标编译均为 58 次。辅助编译从 418 次减至 31 次，墙钟中位数从 241.20 秒降至 82.96 秒，CPU 从 408.54 秒降至 110.93 秒。[另 5 个输入](../paper/evidence/relations-reuse.json)保留 33 次原始目标编译，辅助编译从 96 次减至 6 次，墙钟中位数从 56.98 秒降至 28.41 秒。

## 与 Fulminate 对照

本轮重跑 TeSpec，复用[原始 Fulminate 运行记录](../benchmark/comparison/effects/README.md)，按 C 驱动和代码重新配对。[FormalEval 逐项表](../benchmark/comparison/relations/formaleval.csv)覆盖 367 个输入，其中 273 个有双语规约，209 个的 C 签名、函数体和本地辅助函数在去除注释、空白和预处理行之后相同。余下输入没有用于同代码比较。

| 相同 C 代码的 209 个输入 | 规约判定 | 构建失败 | 异常退出 | 未决 |
| --- | ---: | ---: | ---: | ---: |
| 原版 Fulminate | 47 | 160 | 2 | — |
| 补充配置 | 111 | 88 | 10 | — |
| TeSpec 上轮 | 159 | — | — | 50 |
| TeSpec 本轮 | 182 | — | — | 27 |

原版的 47 个判定中，双方有 46 个一致，TeSpec 尚有 1 个未决。对原版已启动的同代码 49 个输入，含 2 个异常退出，Fulminate 各阶段耗时合计 28.52 秒，其中执行 16.38 秒。TeSpec 在对应的 20 个完整作业上累计 287.07 秒，包含两路检查与逻辑证明。详见[启动与计时数据](../benchmark/comparison/relations/formaleval.json)。

[链接诊断与调用交集](../benchmark/comparison/relations/links.csv)核对了缺失的外部符号。原版的 25 个同代码链接失败输入，均实际用到了 TeSpec 根据声明构造的效果，25 个全部双路通过。以带全称量词的排列规约为例，inline 可以验证一个具体序列是否属于关系，modular 则可从全称假设实例化出客户端需要的等式。这个结果支持在外部实现缺失时使用关系规约，不能据此推出 CN 无法表达同一数学性质。

### 45 组 CN–QCP 配对

[逐项记录](../benchmark/comparison/relations/legacy.csv) · [汇总和安全复核](../benchmark/comparison/relations/legacy.json) · [资源重放](../paper/evidence/relations-owned.json)

1,561 次调用中有 1,505 对满足配对条件，涉及 44 个有有效配对的组、1,493 个不同的 QCP 输入。两路逐项判定与上轮一致。联合共有 1,086 通过、390 失败、29 个安全诊断、0 个错误和 0 个未决，双进程耗时 1,346.30 秒。inline 单独还剩 8 个未决，modular 在这 8 个输入上都确认失败。

原始 Fulminate 有 372 对进入执行，1,126 对插桩失败，7 对链接失败。适配已安装版本后，Fulminate 有 1,093 个通过、412 个失败。TeSpec 的 1,476 个规约判定与适配版逐项一致，另 29 个安全诊断单列。在该组双方均为零未决。构建失败不计为 UNKNOWN。

## 重做实验

[上轮基线](footprints.md)和本轮使用相同的主实验预算。主实验使用 TeSpec `2a0ad38405` 的执行代码、sac `a549f96b07da6bcdd074c692bbcd8d37ded303b1` 和 SMT `2cb25d2e32f48a069cac28c4b1942fc8c756ab65`。原生 Release 与发行版 Linux 执行器采用相同源码，二进制哈希分别见[主表](../paper/evidence/relations.json)与[构建记录](../bin/tespec-symexec.build.json)。主实验统计使用修正候选优先级后的首次完整运行。两次开发预跑只用于定位入口遗漏和求值顺序退化。CN 的两组原始运行记录沿用前期实验。

用仓库内数据复算表格和验证定理可运行以下命令。

```sh
python3 paper/scripts/audit-effects.py
python3 paper/scripts/audit-observations.py
python3 paper/scripts/audit-observations.py --series instantiation
python3 paper/scripts/audit-observations.py --series footprints
python3 paper/scripts/audit-observations.py --series relations
bash paper/build-popl.sh
```

要重做实验，按[驱动生成步骤](main-study.md#复跑)准备 `$QCP` 和 `$FE` 两个入口清单，按[配对步骤](../benchmark/comparison/effects/README.md)准备独立的 CN 原始运行记录及其诊断分支。`$OLD` 和 `$OLD_ALL` 分别指上轮保留原始报告的主实验目录与 CN 配对目录。`$EXE` 和 `$RUNTIME` 分别指当前平台的执行器、QCIP 运行目录。各结果目录需使用新路径。

```sh
b=tools/benchmark
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series relations --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
python3 "$b/branch_queries.py" "$OLD" "$NEW" "$DATA"
python3 "$b/entry_recovery.py" "$OLD" "$NEW" "$DATA"
python3 "$b/guard_study.py" "$OLD" "$DATA/paper/evidence/relations-projection.json"
python3 "$b/guard_study.py" "$OLD" "$DATA/paper/evidence/relations-split.json" --split 8
python3 "$b/guard_study.py" "$OLD" "$DATA/paper/evidence/relations-load.json" --load-only 3
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" \
  --jobs 2 --memory-scope caller
python3 "$b/automation.py" "$NEW" "$DATA" --series relations
D="$DATA/timeout-repeat"
mkdir -p "$D"
python3 - "$QCP" "$FE" "$DATA" "$D" <<'PYTHON'
import json, sys
from pathlib import Path
from tools.benchmark.automation import timeout_targets
qcp, fe, data, out = map(Path, sys.argv[1:])
targets = timeout_targets(data / "paper/evidence/relations-reverse.csv")
print(len(targets), sorted({k[:2] for k in targets}), flush=True)
for suite, src, name in [('qcp', qcp, 'id'), ('fe', fe, 'task')]:
    tasks = {k[1] for k in targets if k[0] == suite}
    rows = [r for r in json.loads(src.read_text()) if str(r[name]) in tasks]
    (out / (suite + '.json')).write_text(json.dumps(rows))
PYTHON
if [ "$(cat "$D/fe.json")" != "[]" ] || [ "$(cat "$D/qcp.json")" != "[]" ];then
/usr/bin/time -p python3 "$b/main_study.py" "$D/serial" --qcp "$D/qcp.json" --fe "$D/fe.json" \
  --without-hints --callback-fallback --workers 1 --binary "$EXE" --runtime "$RUNTIME"
python3 "$b/automation.py" "$NEW" "$DATA" --series relations --repeat "$D/serial"
fi
python3 "$b/depth_study.py" "$DATA/depth" --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/depth/depth.json" "$DATA/paper/evidence/relations-depth.json"
python3 "$b/word_controls.py" "$NEW" "$DATA/controls"
cp "$DATA/controls/words.json" "$DATA/paper/evidence/relations-words.json"
python3 "$b/owned_evidence.py" "$OLD_ALL" "$ALL" "$DATA/paper/evidence/relations-owned.json"
python3 "$b/definition_reuse.py" "$NEW" "$DATA/paper/evidence/relations-definitions.json"
python3 "$b/effect_reuse.py" "$DATA/paper/evidence/relations-sample.json" --repeats 2 --proof-ms 60000 --sample-per-suite 3 \
  --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
python3 "$b/effect_reuse.py" "$DATA/paper/evidence/relations-reuse.json" --repeats 2 --proof-ms 60000 --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" \
  --tasks fe/p090_next_smallest fe/p013_greatest_common_divisor
```

加载 CN 配套环境后，在 `$CN` 下使用 `fe` 和 `primary` 两个实验目录。`$FORMAL_EVAL` 指向固定的 FormalEval 检出，`$RECEIPT` 是 CN 工具链构建记录。

```sh
tables="$DATA/benchmark/comparison/relations"
mkdir -p "$tables"
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series relations --data "$DATA"
```
