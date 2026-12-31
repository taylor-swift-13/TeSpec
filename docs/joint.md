# 以一次 C 调用为单位衡量 Auto

对照[上一版](sharing.md)，固定预算下有 **5 个输入新增实现判定，另有 5 个输入证明不满足前件**。联合判定从 664/765 提高到 669/765（87.45%）。首轮未决从 101 降到 91。按默认成本规则加深循环后，判定数从 670 提高到 675（88.24%），未决从 95 降到 85。没有使用交互证明兜底。

[全部 C 输入](../paper/evidence/joint-c-main.csv) · [398 条 QCP](../regression/qcp-398/joint.csv) · [147 题 FormalEval](../benchmark/formaleval/joint.csv) · [总表](../paper/evidence/joint.json) · [论文](../paper/popl.pdf)

每栏依次为 `PASS / FAIL / INVALID / UNKNOWN`。出口指 inline 有返回值、终态内存且外部调用的执行条件已满足。剩余调用者的 VC 仍可能未决。

| 语料 | 版本 | 出口 | inline | modular | 联合首轮 | 联合加深后 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| QCP | 上版 | 373 | 347 / 6 / 0 / 45 | 333 / 5 / 0 / 60 | 326 / 7 / 0 / 65 | 326 / 7 / 0 / 65 |
| QCP | 本版 | 373 | 350 / 6 / 0 / 42 | 334 / 5 / 0 / 59 | 329 / 7 / 0 / 62 | 329 / 7 / 0 / 62 |
| FormalEval | 上版 | 333 | 332 / 0 / 0 / 35 | 331 / 0 / 0 / 36 | 331 / 0 / 0 / 36 | 337 / 0 / 0 / 30 |
| FormalEval | 本版 | 334 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 339 / 0 / 5 / 23 |
| 合计 | 上版 | 706 | 679 / 6 / 0 / 80 | 664 / 5 / 0 / 96 | 657 / 7 / 0 / 101 | 663 / 7 / 0 / 95 |
| 合计 | 本版 | 707 | 683 / 6 / 5 / 71 | 667 / 5 / 5 / 88 | 662 / 7 / 5 / 91 | 668 / 7 / 5 / 85 |

两版本的驱动、源码和入口摘要一一相符。此前的 706 个完整执行返回相同的值和终态，没有丢失原有判定，另新增一个完整执行。FormalEval 首轮所有示例都得到实现判定的题从 128 道增至 130 道，加深后从 132 道增至 134 道。如果把全部示例均已分类、其中包含无效输入的题也计入，分别是 132 和 136 道。

- [新增出口](../paper/evidence/joint-entries.json)使用相同的入口证明。数组权限匹配提速后，原先超时的调用完成，Auto 用实际返回值和终态中的存储还原输出关系。本轮 `p123` 的 L18 两路均通过。
- QCP 的 340 和 342 号在 inline 闭合，589 号在 modular 闭合。327 号的 inline 四条原始 VC 也已闭合，modular 仍缺读取权限，联合结果保持未决。以上编号只用于定位报告。
- FormalEval 的 `p112` L13 恢复双路通过。此前[相同输入串行复跑](sharing.md)也曾通过，这一项有调度波动，不能单独归因于新规则。

原来因外部函数没有可执行结果而中断的 169 个输入全部双路通过，与上一版持平。435 次外部调用中，322 次由局部条件闭合，43 次借用不变资源，3 次需要入口证明，67 次需要后件守卫。后者有 16 次还要借用资源、6 次还需要入口证明。最终计数没有把这些重叠项重复相加。

## 自动化的判定单位

每个 `main` 提供一组求值后的实参和可观测对象。入口构造、被调函数的结果和出口见证可以有多个选择。它们在检查中出现的位置不同。

1. **选定入口。** 找一个满足 `Require` 的逻辑绑定和分离堆分解。固定实参、已选绑定和调用者保留的单元。缺少定义或一次搜索失败都不足以排除入口。
2. **沿路径构造一次调用。** 有函数体时，inline 执行它，逐次检查实际经过的循环不变式。只有声明时，从前后件提出返回值和堆的变化，为这些选择生成成员资格义务。在它们全部闭合前，后续路径中的失败只能作为候选。
3. **检查同一入口的调用保证。** modular 在调用边界固定同一份帧，按被调规约考虑其允许的结果，并检查断言和循环归纳义务。某一条路径上的成功不能推出这个结论。若后继只观察是否为零，证明这一个事实即可，其他结果及其关联堆仍然保留。
4. **复用证明。** 统一处理不同来源的原始 VC。在变量解释、原始目标、导入、布局和环境一致时，让两路共享一次编译。每个证明根有自己的状态。一批里还有一个根未决，依赖它的调用就不能宣布通过。

统计时保留所有输入。`PASS` 需要两路通过，`FAIL` 需要有效的反证。`INVALID` 记录输入与入口冲突，`UNKNOWN` 记录未能完成的义务。本文的判定率为 `(PASS + FAIL) / 全部输入`。能排除入口是一项独立能力。按 VC 数量计算容易高估大目标的价值，例如证明一百个子目标，仍可能没有完成一次测试。

## 从捕获的堆排除入口

[入口反证](../paper/evidence/joint-rejections.json)先重放被拒绝的候选，再核对原始 C 捕获和两个分支的证明。五个输入在[上一轮](../paper/evidence/sharing-rejections.json)已能证明某个候选与前件冲突。这次保留 C 实参和前件中的约束，去掉所有由工具推测的逻辑值等式。若前件需要的数组与观测从同一地址开始、类型相同，重叠下标就必须读到相同值。检查器反证这个更宽松的命题，从而排除所有相容绑定。

四个输入以 `&&` 连接两个词组，前件要求出现 `and`。另一个输入含有负数，前件要求所有元素非负。公开命令 `run --main` 重放这五个输入得到双路 `INVALID`，同一排序问题中的另外两个输入仍为双路 `PASS`。这说明驱动和前件不相容，究竟要修改哪一方还取决于任务意图。

[形式化结果](../paper/theory/EntryObservations.v)从合法类型化堆和两个子堆分解推出共享读取函数。对于固定长度或带唯一结束位置的序列，还证明了在文中前提下反向成立。当前实现只在[直接整数数组视图](auto.md#入口反证的范围)上做这种排除。C 捕获、QCP 对数组谓词的翻译以及布局仍属可信边界。观测值使用限定的整数和列表构造子编码，以免导入的记号改变观测。

另有八个驱动涉及对任意字符串都可拆分的全局资源。如果允许该外部公理，取一个零字节即可与其要求的严格正值冲突。Auto 保留原有假设范围，这八个仍然未决。推导见[独立的容量分析](closure.md#为什么有些入口找不到见证)。

## 定义缺失时能证明什么

缺少数学函数的实现时，先尝试对所有符合签名的解释证明原 VC。再在未决目标上搜索两个给出相反结论的解释。两个方向都要在同一原始目标下由 Rocq 核验，找到其中一个方向还不足以判断。控制实验使用全零、全一两种常函数。没有找到差异时不宣称目标与解释无关。

[旧版的未决目标](../paper/evidence/sharing-extern-sensitivity.json)中有 28 个进入这个片段。[新版重放](../paper/evidence/joint-extern-sensitivity.json)核对保留的命题。两条初始不变式在两种解释下分别成立和不成立。此时需要补充函数定义或区分两种解释的定律。单独增加 SMT 或证明搜索时间无法从签名推出缺少的事实。这个诊断不改变任何判定。

## 运行效率

[匹配对照](../paper/evidence/sharing-permission-cost.json)覆盖前一轮所有入口已经证明而执行超时的分支，只有一个。将数组权限展开后，先逐一消去地址、类型、宽度都一致的未初始化写权限。含值资源仍须证明值相容。旧、新、新、旧四次原生执行的用时依次为超出 30 秒、6.60 秒、6.76 秒、超出 30 秒。单独把旧版时限放宽到 120 秒后，它用 46.96 秒生成与新版完全相同的目标和执行观测，包括返回值及 1026 个终态单元。此对照只计原生阶段，没有把放宽时限的结果并入主实验。

对于较大的连续存储，Auto 从空间断言读取元素次序，一次构造列表，再由归纳引理和类型转换检查每个单元的位置、步长、类型及总长度。普通空间分解则先匹配剩余堆，再在得到的代换下解决纯约束。两者都须回到原始 VC，不能只凭数组长度或地址命中就释放义务。

[证明复用对照](../paper/evidence/joint-cost.json)从上一版的通过作业中选择每个输入的两路各有一条内核证明的作业。每套语料按作业标识的 SHA-256 排序取前三个，共 11 次调用。依赖复用保持开启，改变入口之后的共享策略，每次启动一个新进程，顺序为关、开、开、关。两次都节省 6 次证明编译和 4 次目标转换编译。将这些重复项按脚本摘要和编译结果补回后，48 项逐一对应。运行时间中位数从 81.28 秒降到 73.93 秒，CPU 时间从 91.60 秒降到 84.46 秒。样本专门测量能共享的工作，不能把 9.05% 的用时降幅外推到整个语料。

主实验用 3 个进程。两版本均保留 761 个普通 C 捕获和 4 个数值回调入口用于计时。四个回调另用[具体 C 驱动](../paper/evidence/joint-callbacks.json)重跑，全部保持未决。上表用这四个 C 结果替换对应数值入口，未把补跑时间混入原有计时。主实验墙钟从 2097.41 秒降至 1858.81 秒（减少 11.38%），含子进程 CPU 时间从 6581.09 秒降至 5943.17 秒（减少 9.69%）。期间有其他实验并发，单次总耗时只描述这两轮实验。

[定义加载](../paper/evidence/joint-definitions.json)在 1473 个请求上把实际解析次数从 1384 降到 175，节省约 0.20 秒。继续优化解析缓存命中率对总耗时的贡献很小。[入口](../paper/evidence/joint-admissions.json)的 796 次成功证明请求用 398 次编译完成。入口之后，在记录完整的[编译凭据](../paper/evidence/joint-requests.json)中，851 次原始证明请求复用 113 次，326 次目标转换复用 71 次。

对触及 64 轮限制的 12 个输入，[统一加深](../paper/evidence/joint-depth.json)到 2048 轮的作业合计 521.57 秒，6 个通过，4 个超时，2 个无法确认入口重放。[按成本加深](../paper/evidence/joint-scheduled.json)要求每路都已通过或在 30/32 秒内触及上限。选中的 6 个全部通过，作业合计 43.12 秒。[公开命令复核](../paper/evidence/joint-cli.json)重新执行 `run --main` 捕获输入，独立得到相同的选择和判定。

## 优先解决哪些未决输入

首轮有 66 个输入两路未决，20 个只剩 modular，5 个只剩 inline。91 个中已有 38 个到达具体出口。按成本加深后的 85 个未决输入如下。每个输入只计算一次。涉及绑定和权限的混合项归入绑定，另有读取权限或边界帧问题时不归入纯证明组。

| 仍需解决的问题 | QCP | FormalEval | 合计 |
| --- | ---: | ---: | ---: |
| 仅剩原始 VC | 25 | 0 | 25 |
| 调用规约和注解的绑定 | 15 | 0 | 15 |
| 无法确认入口 | 3 | 11 | 14 |
| 读取权限和边界帧 | 11 | 0 | 11 |
| 循环上限 | 0 | 6 | 6 |
| 没有候选或候选被拒绝 | 4 | 2 | 6 |
| 执行中断或未完成 | 0 | 4 | 4 |
| 缺函数指针规约或返回类型不支持 | 4 | 0 | 4 |
| 合计 | 62 | 23 | 85 |

[剩余义务](../paper/evidence/joint-automation.json)中，纯证明组的 25 个输入全部涉及堆蕴涵。379 条 VC 里，206 条编译后未闭合，101 条未获调度，48 条运行超时，23 条没有适用规则，1 条只生成诊断。101 条未获调度的目标只涉及两个输入。[正向核对](../paper/evidence/joint-vcs.csv)中 32 条旧目标在相同标识下被证明，390 条保持未决，30 条原式或上下文发生变化。[反向核对](../paper/evidence/joint-reverse.csv)另有 31 条当前目标没有完全一致的旧标识。两侧发生变化的目标集中在两个未决输入上，不能用数量之差宣称证明成功。

**下一步优先把共享前提的堆蕴涵分组。** 先对同一入口的所有目标建立一次资源分解，记录每个目标需要的最小子堆和未确定参数，再用整组参数反向约束同一个调用见证。每个原始目标仍须独立核验。调度时先看哪组有机会让一次调用的两路都闭合，再看单个 VC 的成本。对照实验固定执行和证明预算，同时报告新增联合判定、退化的输入、未获调度目标和 CPU 时间。解释缺失导致真值不定的目标应单列。

## 与 Fulminate 对照

[逐条对照](../benchmark/comparison/joint/formaleval.csv)复用已保存的原生 Fulminate、矛盾后件负控和补充配置的执行记录，本轮重新运行 TeSpec。相同代码指去除注解、空白与预处理指令后，函数签名、主体和局部辅助定义的 C 记号一致。两种规约仍可在整数和所有权语义上有差异。

| FormalEval | 输入 | 原生判定 | 补充配置判定 | TeSpec 首轮判定 | 首轮无效 | 首轮未决 | 加深后判定 | 加深后未决 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 有两种规约 | 273 | 80 | 150 | 263 | 5 | 5 | 265 | 3 |
| 相同代码 | 209 | 47 | 111 | 201 | 4 | 4 | 202 | 3 |

同代码上，原生 Fulminate 有 160 次构建失败、2 次异常退出。双方首轮均有判定的 46 次全部一致。加深后，47 次原生判定全部一致。只看能启动的 49 次原生调用，原生各阶段合计 28.5 秒，TeSpec 对应 20 个作业共 204.0 秒，包含双路执行和证明。端到端判定覆盖更广，原生可启动时运行更快。把构建失败计入逻辑未决会混淆两个指标。

[链接记录](../benchmark/comparison/joint/links.csv)表明，同代码的 25 次原生链接失败都涉及分配辅助函数。补充配置的 82 次链接失败中，17 次涉及排序函数，TeSpec 均能通过双路检查。这里利用的是没有可链接函数体时仍能对数学关系和资源变化提出见证、再核验所需事实的能力。仅凭这些构建差异不能比较两种规约语言的表达能力。

### 45 组 CN–QCP 对照

[公开逐条结果](../benchmark/comparison/joint/legacy.csv)与上一版的 1505 行逐列相同。44 组有合格配对，1 组没有。1493 个不同的 QCP 输入得到 1505 对结果，含 1086 个 `PASS`、390 个 `FAIL` 和 29 个执行安全诊断。双进程墙钟时间从 1236.53 秒降至 1063.52 秒，两次测试期间都有其他实验运行。

将注解移植到在用 CN 工具链后，Fulminate 在这 1505 对上有 1093 个通过、412 个失败。两边都有规约判定的 1476 对全部一致。余下 29 对在 CN 中 7 次通过、22 次失败。在[安全复查](../benchmark/comparison/joint/legacy.json)覆盖的 27 个不同驱动中，UBSan 复现了 9 次有符号溢出和 1 次空指针读取。静态分析还发现一个未初始化读取，涉及 3 对。其余 16 对使用了有效地址，但规约没有提供访问权限。

在这个子集上，移植版 CN 的规约判定数更高。若要缩小差距，应首先检查读写所需资源能否从调用者规约中导出。在证明权限不足或排除未定义行为之前，不能用后件判定代替安全诊断。

## 复核与重跑

在仓库根目录运行以下命令。前两项从发布的证据重算实验统计及论文两张主表。最后一项重新检查形式化证明和 PDF。

```sh
python3 paper/scripts/audit-observations.py --series joint
python3 paper/scripts/check-call-tables.py
bash paper/build-popl.sh
```

从 C 重新生成原始报告时，[输入清单和实验环境](streams.md#复核与重跑)与[上一轮](sharing.md#复核与重跑)相同。`$OLD` 是上一轮的原始报告目录，`$OLD.log` 为当时的计时日志。`$NEW`、`$DATA` 和 `$ALL` 使用新目录。`$CN` 保存 Fulminate 原始执行及负控，`$FORMAL_EVAL` 为题库根目录。原始报告需要保留驱动、编译依赖及证明脚本。请使用可信的本地报告。`OLD` 对应 `sharing` 的全量运行。重试和解释依赖实验单独保存，不修改主实验的报告。

```sh
set -eu
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
b=tools/benchmark
ev="$DATA/paper/evidence"
tables="$DATA/benchmark/comparison/joint"
mkdir -p "$ev" "$tables"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series joint --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series joint "$OLD" "$NEW" "$DATA"
done
python3 - "$ev/joint-reverse.csv" "$QCP" "$FE" "$DATA" <<'PYDATA'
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
  python3 "$b/automation.py" "$NEW" "$DATA" --series joint --repeat "$DATA/repeat"
else
  python3 "$b/automation.py" "$NEW" "$DATA" --series joint
fi
python3 "$b/paired_admissions.py" "$NEW" "$ev/joint-admissions.json"
python3 "$b/binding_evidence.py" "$NEW" "$DATA" --series joint
python3 "$b/paired_requests.py" "$NEW" "$ev/joint-requests.json"
python3 "$b/extern_sensitivity.py" "$OLD" paper/evidence/sharing-reverse.csv "$ev/sharing-extern-sensitivity.json"
python3 "$b/extern_sensitivity.py" "$NEW" "$ev/joint-reverse.csv" "$ev/joint-extern-sensitivity.json"
python3 "$b/effect_reuse.py" "$ev/joint-cost.json" --qcp "$QCP" --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" --paired-requests --proof-ms 20000 \
  --tasks fe/p100_make_a_pile fe/p121_solutions fe/p124_valid_date qcp/479 qcp/469 qcp/769
python3 "$b/definition_reuse.py" "$NEW" "$ev/joint-definitions.json"
python3 "$b/ground_rejections.py" "$NEW" "$ev/joint-rejections.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/joint-callbacks.json"
for trial in scheduled depth; do
  flag=
  if [ "$trial" = scheduled ]; then flag=--fit-timeout; fi
  python3 "$b/depth_study.py" "$DATA/$trial" --retry-from "$NEW" --qcp "$QCP" \
    --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" $flag
  cp "$DATA/$trial/depth.json" "$ev/joint-$trial.json"
done
python3 "$b/cli_depth.py" "$NEW" "$ev/joint-depth.json" "$DATA/cli"
cp "$DATA/cli/cli.json" "$ev/joint-cli.json"
python3 "$b/driver_panel.py" --data "$DATA" --series joint
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series joint --data "$DATA"
python3 paper/scripts/check-call-tables.py --data "$DATA"
```

匹配时间的对照还需要上一版原生执行器 `$OLD_EXE`，与 `$EXE` 使用相同的操作系统、架构和构建配置。脚本按首轮双路报告选择入口已证明但执行超时的所有输入，以旧、新、新、旧的顺序分别启动新进程。额外延时只用于核对观测。

```sh
python3 tools/benchmark/permission_cost.py "$OLD" --old "$OLD_EXE" --new "$EXE" \
  --diagnostic-seconds 120 --output "$DATA/permission-cost.json"
```
