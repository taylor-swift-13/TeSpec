# 哪些改动能让一次 C 调用得到完整判定

[765 个 C 输入](../paper/evidence/covers-c-main.csv) · [398 条 QCP](../regression/qcp-398/covers.csv) · [147 题 FormalEval](../benchmark/formaleval/covers.csv) · [双路统计](../paper/evidence/covers.json) · [论文](../paper/popl.pdf)

同一批输入、同一预算下，[上版](joins.md)首轮判定 673 次，本版 **675 次**。首轮未决从 87 降至 85。选择性加深后，判定从 679 增至 **681**，未决从 81 降至 **79**。两轮都有 5 个输入被证明不满足前件。整批首轮墙钟缩短 22.3%，CPU 时间增加 0.4%。

最初因外部函数调用无法具体化而停下的 169 个输入来自 71 道题，两版都已全部到达出口并通过双路检查。435 次调用中，322 次局部闭合，43 次需要确认借用，3 次需要前件证明，67 次需要出口守卫。最后一类中有 16 次还需确认借用，6 次还需前件证明。**本版新增的判定来自其他输入。**

## 固定输入对比

每格顺序为 `PASS / FAIL / INVALID / UNKNOWN`。出口要求有实际返回、终态内存和已确认的外部调用效果。主批次从 761 个 C 输入直接捕获入口。另 4 个输入需要[回调驱动](../paper/evidence/covers-callbacks.json)，均已补跑，两路都未决。表中这 4 项只计一次。

| 语料 | 版本 | 出口 | inline | modular | 联合首轮 | 联合加深后 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| QCP | 上版 | 373 | 348 / 6 / 0 / 44 | 337 / 5 / 0 / 56 | 333 / 7 / 0 / 58 | 333 / 7 / 0 / 58 |
| QCP | 本版 | 373 | 351 / 6 / 0 / 41 | 338 / 5 / 0 / 55 | 335 / 7 / 0 / 56 | 335 / 7 / 0 / 56 |
| FormalEval | 上版 | 333 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 339 / 0 / 5 / 23 |
| FormalEval | 本版 | 334 | 334 / 0 / 5 / 28 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 339 / 0 / 5 / 23 |
| 合计 | 上版 | 706 | 681 / 6 / 5 / 73 | 670 / 5 / 5 / 85 | 666 / 7 / 5 / 87 | 672 / 7 / 5 / 81 |
| 合计 | 本版 | 707 | 685 / 6 / 5 / 69 | 671 / 5 / 5 / 84 | 668 / 7 / 5 / 85 | 674 / 7 / 5 / 79 |

两版逐一核对所有输入的源码、主函数和入口摘要。共同确认出口的 706 次执行，返回值和终态内存全部相同。新增出口是 FormalEval 的 `p112` 第 13 行示例，仍有 modular 证明未完成。QCP 37、40 的 inline 也恢复通过，modular 仍缺读权限。FormalEval 首轮有 130 道题的全部示例得到规约判定，加深后为 134 道。把排除的入口也算作已分类，分别是 132 道和 136 道。

本版联合判定只新增 QCP 231 和 588。231 有下文的交叉实验支撑。588 在[上版串行复跑](joins.md#固定输入对比)中也通过过，无法排除时序影响。这一轮有两个以前通过、现在仍是同一命题却未决的 VC，分别来自 480、580，串行重跑均恢复。保留首轮结论，不把复跑结果回填。

## 为什么以一次输入为单位

从同一个 `main` 捕获实参、别名、对象范围和初始化内容。inline 跟随有函数体的调用，逐轮观察实际到达的循环不变式。遇到声明时，尝试给出一个合法后继，所有相关前提和出口守卫都要成立。modular 需要覆盖规约允许的后继，检查调用边界、断言和循环归纳义务。一个输入要通过，两路都得通过。只要有可核验的失败就保留失败。本实验中 `INVALID` 的输入都由两路排除了入口。其余未决的输入计入 `UNKNOWN`。

一次输入可能有数百条 VC，其中任何一条未决都可能挡住通过。反过来，证明大量 VC 也可能没有新增判定。主指标用初次固定预算下通过或失败的输入数，另报每分钟的判定数、确认的出口数、排除的入口和选择性加深的增量。交互证明和诊断重放均不计入主结果。

### 本轮改变了什么

- **局部注解的作用域**。把当前调用已确定的自由值同时代入 `which implies` 两侧，然后分别打开局部量词。递归调用使用本层环境。后件中的存在量词可以遮蔽同名的入口值。测试直接检查 QCP 导出的原始命题。
- **外部调用的逻辑实参**。只剩一个未定实参时，从调用者和最近一次外部调用的关系原子里，分别找出完整匹配每个需求原子的值。对非空集合求交，只有一个值时才提议它。前一次调用的未证事实只能给出候选。完整的前一次出口和这一次入口各自接受原始 VC 检查，即使两次调用都不占用堆。见[规则与搜索限制](auto.md#同一个逻辑参数出现多次时)。
- **同一组见证决定逻辑数据和资源**。只打开两边最外层的定义，匹配类型和地址，将读出的值传给其他资源。已知列表若由两段拼成，每个切分都要同时证明两段的关系、单元内容和分离约束。[合成检查](../tests/test_auto_spatial_folding.py)中，资源顺序改变不影响成功，改动偏移、存储值或重复要求同一资源都不能得到证明。
- **证明并发**。两个分支可以同时进行正向 Rocq 检查，等待编译或共享依赖时不占用 Z3 锁。反证和 SMT 计算仍然串行。按内容复用定义和编译结果，各分支独立审计原始证明根与假设。

[形式化结果](../paper/theory/CallObservations.v)区分了“只有一个观测候选”和“只有一个合法见证”。若每个合法见证都在所有非空候选集合里，交集唯一时检查该值就是完整判定。缺少覆盖时，证明成功可以确认见证，失败不能排除没有观测到的值。该证明从已解析的类型、原子匹配结果和断言语义出发。

### 两个修改分别贡献了什么

[交叉实验](../benchmark/comparison/covers/implications/README.md)取上一轮所有带未决局部蕴涵的输入。固定源码、C 主函数、入口和预算，用两版执行器和两版 Auto 做四种组合，正序、逆序各测一次。下表给出每次重复中 modular 没有闭合的 VC 下标。inline 全部通过，入口、返回值和终态均一致。

| 输入 | 上版 | 只换执行器 | 只换 Auto | 同时更新 |
| --- | --- | --- | --- | --- |
| 231 | 0、1、2 | 1、2 | 0 | 全部通过 |
| 372 | 0、3、7、8、9、10、11 | 同左 | 同左 | 同左 |

231 的第 0 条要求当前状态满足局部注解的前提，第 1 条是局部蕴涵，第 2 条是返回条件。只换 Auto 已经能证明原先的第 1 和第 2 条。执行器把第 0 条里的任意列表换成这次实际输入确定的列表，才获得整次判定。372 已代入入口的关系参数，但仍然需要新的证明。

同一个输入在两版执行器上，简化显示的条件可以相同，Rocq 的量词和命题却可能不同。实验只在执行器相同的两组间比较同一个证明目标。更换执行器时只比较同一个输入上各自原始命题的判定。

## 剩下的自动化问题

按[同一输入上两路合并后的阻碍](../paper/evidence/covers-automation.json)计数。首轮 85 个未决输入中，66 个两路都未决，16 个只有 modular 未决，3 个只有 inline 未决。以下各组互斥。

| 首轮未决原因 | 输入 | 选择性加深后 |
| --- | ---: | ---: |
| 仅余原始 VC | 22 | 22 |
| 入口证明被拒或超时、缺少合法候选或入口未确认 | 20 | 20 |
| 循环展开上限 | 12 | 6 |
| 仅读权限未确认 | 7 | 7 |
| 仅注解未绑定 | 7 | 7 |
| 仅函数指针缺规约、调用绑定未定或返回类型不支持 | 7 | 7 |
| 两路执行都不完整 | 3 | 3 |
| 同一输入有多类阻碍 | 7 | 7 |
| 合计 | 85 | 79 |

22 个只缺证明的输入共有 355 条未决 VC。一个输入占 123 条，另有 5 个输入各不超过 5 条，合计 22 条。没有输入只差 1 条。按当前目标分布，若能证明全部堆蕴涵，至多新通过 2 个输入。再覆盖返回条件，至多 9 个。加入调用及其他局部求解留下的义务，至多 16 个。单独补上所有 25 条超时和 89 条尚未调度的 VC，没有一个输入能因此通过。这是固定其他 VC 结果时的上界，反证一条原始义务也可能直接得到失败判定。

### 下一步先做什么

1. **让调用前后和返回点共享可核验的见证。** 对每条原始 VC 记录量词作用域、已知值、所需资源和生成该事实的证明。跨 VC 复用候选，分别证明适用性、局部性质和返回条件。优先尝试能让整次输入得到判定的组合。不能把 inline 的某个合法选择直接用于 modular 的全称结论。
2. **把资源归属和内容变化分开。** [调用关系实验](../paper/evidence/covers-projection.json)中，6 个分支证明了纯逻辑投影，4 个没有候选。已证明投影对应 3 个输入，分别有 1、2、24 个候选，内核选中第 1、1、12 个，9 个反例均被排除。三个输入依然未决。要把调用前的堆拆成原样归还、可修改、调用者保留三部分，再证明调用后对应部分的覆盖与分离。两个不同地址可以含有相同的逻辑数据，数据排列不能推出地址排列。
3. **让调度器估计完整判定的增量。** 从触发的原始义务、两路进展和已花时间估算一次重试的价值。对需要缺失数学定义的命题，先检查能否找到两个兼容解释给出相反答案，再决定请求额外定义还是送交 ITP。以留出的程序族评估增益，保留首轮结果和独立重试成本。

[解释依赖检查](../paper/evidence/covers-extern-sensitivity.json)对 18 个目标尝试了不同函数解释。2 个目标在两种兼容解释下有相反的内核判定。继续枚举调用见证无法替代这类缺失的语义信息。

## 运行时间与复用

采用同一台 Apple M5 Pro 和三个工作进程。首轮墙钟由 2,105.97 秒降至 1,636.79 秒，含子进程的 CPU 时间从 6,528.17 秒增至 6,555.03 秒。每分钟判定数从 19.17 增至 24.74。QCP 作业累计 2,187.99 秒，FormalEval 作业累计 2,626.75 秒。作业间有重叠，另有其他实验并发。整批差异无法归因到某一条规则。

[定义重放](../paper/evidence/covers-definitions.json)核对了 1,475 次请求。缓存让解析次数从 1,387 降到 175，实测节省约 0.20 秒。[入口证明](../paper/evidence/covers-admissions.json)的 796 次请求只需 398 次编译。[后续请求](../paper/evidence/covers-requests.json)中，860 次证明复用 113 次，326 次求值复用 71 次。[依赖前缀对照](../paper/evidence/covers-prefix.json)用 8 个不同入口，在两种运行顺序下均将依赖编译从 30 次降到 22 次，墙钟中位数从 15.90 秒降到 12.55 秒。

[锁范围对照](../benchmark/comparison/covers/lock-study/README.md)在上版上只改一处同步方式。取五个作业的八个输入，按 A、B、B、A 顺序启动独立进程。两路均有证明负载。65 条 VC 的目标、假设、证明脚本和判定保持不变。墙钟中位数由 53.545 秒降至 38.280 秒，减少 28.5%，CPU 时间由 54.150 秒升至 54.895 秒。

[入口之后的复用](../paper/evidence/covers-cost.json)则在本版上只切换跨分支复用。在上版每个输入两路各有一条内核证明的通过作业中，各语料按作业名的 SHA-256 排序取前三个，共 11 个输入。两次重复均少编译 6 个证明、4 个求值脚本，目标编译次数从 48 降至 38。CPU 时间中位数从 106.54 秒降至 98.61 秒，墙钟中位数却从 79.98 秒升至 86.80 秒。共享能减少重复工作，两路相互等待的代价要单独测量。两组小实验选样不同，不能相加。

[循环重试](../paper/evidence/covers-scheduled.json)从 64 轮加深到 2,048 轮。只选择两路都已通过或在预算的 1/32 内达到循环上限的输入，6 个全部通过，重试作业累计 48.29 秒。[对全部 12 个加深](../paper/evidence/covers-depth.json)也是这 6 个通过，另有 4 个执行超时、2 个不能重放入口，累计 529.89 秒。两组重试分别计时，不纳入首轮。

## 与 Fulminate 对照

[FormalEval 逐条对照](../benchmark/comparison/covers/formaleval.csv)复用已保存的 Fulminate 原生运行、负控和补充配置记录，本轮重跑 TeSpec。相同代码要求去掉注解、空白和预处理指令后，函数签名、主体和局部辅助定义的 C 记号一致。两种规约的数学语义仍可能不同。

| 匹配条件 | 输入 | 原生判定 | 补充配置判定 | TeSpec 首轮判定 | 首轮无效 | 首轮未决 | 加深后判定 | 加深后未决 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 有两种规约 | 273 | 80 | 150 | 263 | 5 | 5 | 265 | 3 |
| 相同代码 | 209 | 47 | 111 | 201 | 4 | 4 | 202 | 3 |

相同代码的 209 个输入中，原生 Fulminate 有 160 次构建失败、2 次异常退出。双方首轮都有判定的 46 个结论全部一致，加深后 47 个全部一致。只看原生能够启动的 49 次，Fulminate 各阶段合计 28.5 秒，TeSpec 对应的 20 个作业合计 195.54 秒，包含两路执行和证明。构建失败和逻辑未决属于不同环节，不能用两者的差额衡量逻辑表达能力。

[链接记录](../benchmark/comparison/covers/links.csv)中，原生链接缺分配函数的 25 次调用都通过了双路检查。补充配置有 17 次明确缺排序函数，TeSpec 根据关系和资源规约完成判定。这里的优势是能够在函数没有可链接实现时证明后继所需的性质。字符串排序的 3 个输入则需要尚未闭合的堆关系。

### 45 组 CN–QCP 对照

[1,505 对结果](../benchmark/comparison/covers/legacy.csv)与上一版逐行一致。45 组中有 44 组满足配对条件，共 1,493 次不同的 QCP 调用。TeSpec 有 1,086 个通过、390 个失败、29 个执行安全诊断。双进程耗时从 1,232.73 秒升至 1,265.68 秒。将注解移植到在用 CN 工具链后，Fulminate 有 1,093 个通过、412 个失败。双方都有规约判定的 1,476 对全部一致。

[安全复查](../benchmark/comparison/covers/legacy.json)中，UBSan 复现 9 次有符号整数溢出和 1 次空指针读取。静态分析识别了一个未初始化读取，涉及 3 对。另有 16 对的首个动作是 14 次读取和 2 次写入。指针指向调用者保留的活单元，前件 `emp` 给被调方空堆。一个类型化存储至少覆盖其首字节。空堆与调用者保留的堆分离，因而无法提供访问权限。见[形式化证明](../paper/theory/FramedAccess.v)。

[变更前后件的对照](../benchmark/comparison/covers/access.json)要求首个动作是无条件解引用实参，两路同一位置、同一访问类型，捕获的帧确实提供该单元。16 对只还原原始前件时都报告后件失败，两者一起还原则全部通过。这个实验确定了访问权限缺失，仍保留原始 29 个诊断，未将任一项补记为规约失败。

移植版在这里有更多规约判定。原生 CN 在 1,505 对中有 372 次能启动，282 次还满足相同代码条件。这 282 对中，双方给出规约判定的 259 对有 256 对一致，3 对涉及无符号回绕。补入模 `2^32` 的整数语义后可消除差异。两个比较中，注解是否移植会影响能否运行，算术和所有权语义会影响判定，均需要单独报告。

## 复核与重跑

本轮测试使用 TeSpec `e4427eb65c` 同步的执行器，sac 版本为 `e3dfd81093`。全量实验用 macOS 原生构建，仓库分发同源 Linux x86-64 构建。[构建记录](../bin/tespec-symexec.build.json)和[实验记录](../paper/evidence/covers.json)分别保存两个二进制的摘要。两种平台上的 6 组调用正反例得到相同的执行器输出。

在仓库根目录，前两条命令核对逐项证据和论文主表，第三条重检 Rocq 证明并排版。

```sh
python3 paper/scripts/audit-observations.py --series covers
python3 paper/scripts/check-call-tables.py
bash paper/build-popl.sh
```

如需从 C 重新执行，[输入清单和实验环境](streams.md#复核与重跑)与[上一轮](joins.md#复核与重跑)相同。`$OLD` 是上一轮的原始报告目录，`$OLD.log` 为当时的计时日志。`$NEW`、`$DATA` 和 `$ALL` 使用新目录。`$CN` 保存 Fulminate 原始执行及负控，`$FORMAL_EVAL` 为题库根目录。启用与原始报告相同的 Fulminate 工具环境。原始报告需要保留驱动、编译依赖及证明脚本。请使用可信的本地报告。`OLD` 对应 `joins` 的全量运行。重试和解释依赖实验单独保存，不修改主实验的报告。

```sh
set -eu
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
b=tools/benchmark
ev="$DATA/paper/evidence"
tables="$DATA/benchmark/comparison/covers"
mkdir -p "$ev" "$tables"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series covers --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series covers "$OLD" "$NEW" "$DATA"
done
python3 - "$ev/covers-reverse.csv" "$QCP" "$FE" "$DATA" <<'PYDATA'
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
  set --
  for suite in qcp fe; do
    if [ "$(cat "$DATA/$suite-repeat.json")" != '[]' ]; then
      set -- "$@" "--$suite" "$DATA/$suite-repeat.json"
    fi
  done
  python3 "$b/main_study.py" "$DATA/repeat" "$@" --without-hints --callback-fallback \
    --workers 1 --binary "$EXE" --runtime "$RUNTIME"
  python3 "$b/automation.py" "$NEW" "$DATA" --series covers --repeat "$DATA/repeat"
else
  python3 "$b/automation.py" "$NEW" "$DATA" --series covers
fi
python3 "$b/prefix_replay.py" "$NEW" "$ev/covers-prefix.json"
python3 "$b/paired_admissions.py" "$NEW" "$ev/covers-admissions.json"
python3 "$b/binding_evidence.py" "$NEW" "$DATA" --series covers
python3 "$b/paired_requests.py" "$NEW" "$ev/covers-requests.json"
python3 "$b/extern_sensitivity.py" "$NEW" "$ev/covers-reverse.csv" "$ev/covers-extern-sensitivity.json"
python3 "$b/effect_reuse.py" "$ev/covers-cost.json" --qcp "$QCP" --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" --paired-requests --proof-ms 20000 \
  --tasks fe/p100_make_a_pile fe/p121_solutions fe/p124_valid_date qcp/479 qcp/469 qcp/769
mv "$ev/covers-cost" "$DATA/reuse-raw"
python3 "$b/definition_reuse.py" "$NEW" "$ev/covers-definitions.json"
python3 "$b/ground_rejections.py" "$NEW" "$ev/covers-rejections.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/covers-callbacks.json"
for trial in scheduled depth; do
  flag=
  if [ "$trial" = scheduled ]; then flag=--fit-timeout; fi
  python3 "$b/depth_study.py" "$DATA/$trial" --retry-from "$NEW" --qcp "$QCP" \
    --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" $flag
  cp "$DATA/$trial/depth.json" "$ev/covers-$trial.json"
done
python3 "$b/cli_depth.py" "$NEW" "$ev/covers-depth.json" "$DATA/cli"
cp "$DATA/cli/cli.json" "$ev/covers-cli.json"
python3 "$b/driver_panel.py" --data "$DATA" --series covers
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 "$b/closed_projection.py" "$NEW" "$ev/covers-projection.json"
python3 "$b/access_audit.py" "$ALL" --panel "$tables/legacy.csv" \
  --controls "$DATA/controls" --output "$tables/access.json"
python3 paper/scripts/audit-observations.py --series covers --data "$DATA"
python3 paper/scripts/check-call-tables.py --data "$DATA"
```
