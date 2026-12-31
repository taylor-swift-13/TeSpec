# 从 C 调用到可复核的规约判定

[全部 C 入口](../paper/evidence/sharing-c-main.csv) · [QCP 398 条](../regression/qcp-398/sharing.csv) · [FormalEval 147 题](../benchmark/formaleval/sharing.csv) · [前一版](closure.md) · [论文](../paper/popl.pdf)

## 如何衡量自动化

输入由具体的 C `main` 给出。两套题共 765 个输入，包含 398 条 QCP 规约的各一个入口、FormalEval 的 367 个示例。同题多例还按题统计，要求题内所有示例都能判定。工具自行恢复逻辑变量和类型，保留原先提供的六个外部函数体。所有统计止于 Auto，未使用交互证明。一个调用已经返回，仍可能留下需要证明的客户端条件。

首轮可判定 **664/765（86.80%）**，其中 7 个 FAIL。上轮是 663/765。按成本加深循环后可判定 **670/765（87.58%）**。表中三元组依次为 PASS、FAIL、UNKNOWN。外部调用子集已经包含在 FormalEval 内。

| 首轮 | 完整退出 | inline | modular | 联合 | 上轮联合 UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: |
| QCP 398 | 373 | 347 / 6 / 45 | 333 / 5 / 60 | 326 / 7 / 65 | 67 |
| FormalEval 367 | 333 | 332 / 0 / 35 | 331 / 0 / 36 | 331 / 0 / 36 | 35 |
| 合计 765 | 706 | 679 / 6 / 80 | 664 / 5 / 96 | 657 / 7 / 101 | 102 |
| 外部调用 169 | 169 | 169 / 0 / 0 | 169 / 0 / 0 | 169 / 0 / 0 | 0 |

- QCP 590 和 735 从 UNKNOWN 变为 PASS，`p112_reverse_delete` 第 13 行的输入从 PASS 变为 UNKNOWN。两版共同完成的 706 次执行，返回值和终态内存摘要逐项一致。
- 在最初被外部调用阻断的 169 个输入上，Auto 均构造出返回值和终态内存，证明了所需的调用条件，并通过两路检查。上一版也通过了这 169 个输入。
- [同一查询的去向](../paper/evidence/sharing-vcs.csv)覆盖上轮 453 条开放 VC。8 条获得证明，415 条仍未决，30 条身份改变。后者不计为已证明。[反向记录](../paper/evidence/sharing-reverse.csv)从本轮 452 条开放 VC 出发，另查出 7 条以前有证明的相同目标。

[计时实验](../paper/evidence/sharing.json)与上版一样包含 761 个普通 C 驱动和 4 个历史数值回调。判定表采用另行运行的 [4 个回调 main](../paper/evidence/sharing-callbacks.json)。3 个缺函数指针规约，1 个缺逻辑解释，两种输入方式都未决。单独复查、加深、重放和对照实验用时另计。

## 调用、资源与证明

1. 在目标调用点捕获实参、对象范围和初始内存。QCP 检查 Require，保留没有交给函数的调用者帧。inline 观察实际到达的循环头，包括被调函数里的循环。modular 检查断言和不变式的归纳义务。
2. 对只有声明的调用，从当前可用的资源构造候选返回值和后继堆。把仍需证明的关系保留为原始 VC。一次路径测试需要证明所选结果合法。modular 还要检查规约允许的其他结果。两者可以共享同一次证明请求，不能代替对方的结论。
3. 需要改变资源的描述方式时，在冻结的导入环境里查找[空间定理](../spectest/auto_spatial_rules.py)。先尝试展开存在量，再尝试把内存单元组合成谓词并合并相邻资源。两个前提使用同一组代入，必须证明所有附加条件，原有帧也必须完整保留。每种操作最多选四条候选定理，打包和合并分别至多八步。[Rocq 证明](../paper/theory/ResourceCuts.v)给出了合法子堆上的组合与加帧规则。复用同一条定理两次仍需要两份不相交的资源。
4. 对空堆上的纯命题，如果实参都能从已有等式中确定，先尝试直接证明原目标。这样可以避免为了化简一个空堆引入函数外延性和命题外延性。[切分测试](../tests/test_auto_list_cuts.py)要求正例的证明不依赖任何公理，同时检查两个无解输入和一个修改后的谓词。
5. [调度器](../spectest/auto_decide.py)在多根批次中对每个目标和每种候选策略分别限时。某个策略的失败可以留出时间尝试其他见证。所有尝试仍受批次和组的原有截止时间限制。搜索失败只说明当前方法没有证明它。

原先在外部声明处停止的 169 个输入覆盖 71 道题。435 个外部调用中，322 个局部完成，43 个归还借用资源，3 个单独证明前件，45 个单独证明后件，16 个同时借用资源和证明后件，6 个需要证明前后件。完整退出要求所有授权条件均已满足。见[条件如何产生](branches.md#从调用关系里提取分支条件)和[绑定凭证](../paper/evidence/sharing-bindings.json)。

## 复用节省了什么

[同一作业内的编译请求](../spectest/paired_entry.py)分为入口、原始证明和逻辑项导出。只有编译器和环境、目标布局、依赖对象、原始源码及其与证明脚本的分界、目标顺序、大小前提和最终编译内容均匹配，另一条执行路径才能使用先完成的记录。等待者仍受自己的时限约束。编译失败或可能残留开放目标的批次不共享。两路分别检查证明依赖与假设，导出的逻辑项也要各自解码、求解。

[入口证明](../paper/evidence/sharing-admissions.json)中，398 次编译服务了 796 个成功请求。[入口之后的编译](../paper/evidence/sharing-requests.json)只统计保存有完整凭证的请求。852 次原始证明请求对应 739 次编译，326 次逻辑项导出对应 255 次编译，共少编译 184 次，覆盖 89 个作业的 138 个输入。未留完整凭证的尝试不进入这个分母。

[定义加载](../paper/evidence/sharing-definitions.json)在相同的 1,473 次请求上重放，开启缓存后解析次数从 1,384 降至 175，时间中位数从 1.29 秒变为 1.08 秒。环境和拒绝记录相同。

[受控实验](../paper/evidence/sharing-cost.json)固定入口和依赖复用，只切换后续的跨路编译复用。取上版所有输入均有 C 驱动、双路通过、每路各有一个内核验证 VC 的作业，按 `SHA256(语料名/作业名)` 升序各取三个，共 11 个输入。单工作进程按关、开、开、关交替，每次使用新进程。每组 20 秒。

| 每轮 | 关闭 | 开启 |
| --- | ---: | ---: |
| 目标编译 | 48 | 38 |
| 辅助编译 | 31 | 31 |
| 墙钟中位数（秒） | 86.74 | 74.28 |
| CPU 中位数（秒） | 97.25 | 84.83 |

每轮减少 6 次原始证明编译和 4 次逻辑项导出。把共享请求按源码摘要和退出状态补回后，编译记录的多重集完全一致。四轮的执行观测和 VC 判定也一致。这个样本的墙钟时间下降 14.4%，样本只覆盖可成功证明的作业。全量耗时还包含超时、未决输入和并发负载。

## 哪些输入仍未决

全量三进程测量中，墙钟时间从 2,046.31 秒变为 2,097.41 秒（+2.50%），含子进程的 CPU 时间从 6,508.80 秒变为 6,581.09 秒（+1.11%）。每个判定的 CPU 成本计入未决工作后从 9.82 秒变为 9.91 秒。测量期间有其他实验在运行，单次全量计时不能单独说明哪项改动起作用。

[按联合输入分解](../paper/evidence/sharing-automation.json)，仅 inline 未决 7 个，仅 modular 未决 21 个，两路都未决 73 个。只剩原始 VC 的输入有 29 个，涉及 406 条未决 VC，其中 217 条编译完成但没有找到证明，101 条尚未开始就用完了组预算，36 条在运行中超时。

在不增加总组预算的前提下，Auto 回收未用时间，验证了 22 条 VC。这些证明涉及 12 个输入，其中 6 个双路通过。本轮新增的 7 条未决 VC 都来自 `p112_reverse_delete` 同一个输入的 modular 检查。串行重跑整个作业时，Auto 独立证明了全部 7 条，该输入双路通过。[另行复编旧脚本](../paper/evidence/sharing-replay.json)时重新核对目标、布局前提和依赖，每批最多 60 秒，也恢复了 7/7 条。两次诊断均不回填首轮结果。

[入口反证](../paper/evidence/sharing-rejections.json)中有 5 个示例给定的值与前件冲突。另有 8 个输入在额外资源拆分公理下可以推出矛盾。对照[前一版诊断](closure.md#为什么有些入口找不到见证)时，逐一核对原始目标、上下文、绑定、C 驱动、入口及生成源码。该公理不在 Auto 的允许范围内。这两组结果均未计为实现通过或失败。

### 如何优先提高自动判定率

按[每个 C 输入](../paper/evidence/sharing-c-main.csv)加深后的联合结果统计。一个输入只计一次。两路原因不同时，有绑定问题的归入绑定组，读取权限和帧问题归入资源组，其余混合执行问题归入执行中断组。

| 未决原因 | QCP | FormalEval | 合计 |
| --- | ---: | ---: | ---: |
| 只剩原始 VC | 28 | 1 | 29 |
| 无法确认入口 | 3 | 16 | 19 |
| 规约或注解绑定，含同时缺少调用权限 | 15 | 0 | 15 |
| 读取权限或边界帧 | 11 | 0 | 11 |
| 循环受限 | 0 | 6 | 6 |
| 没有候选或候选被拒绝 | 4 | 2 | 6 |
| 执行中断或未完成 | 0 | 5 | 5 |
| 缺函数指针规约或返回类型不支持 | 4 | 0 | 4 |
| 合计 | 65 | 30 | 95 |

优先看能让多少个输入完成双路判定。只剩原始 VC 的 29 个输入中，28 个涉及堆蕴涵，只有一个输入仅剩一条 VC。未能启动的 101 条 VC 集中在两个输入上。下一步应按输入收集所有原始目标，提取共同的前提和资源分解，先让每个目标获得一次尝试，再用剩余预算搜索其他见证。最后仍须逐条检查原目标。按相同预算比较两种调度下完整判定的输入数，另报首轮覆盖率和重复运行的一致率。

入口组需要先区分前件冲突和找不到见证。只有通过原始前件检查的绑定才能交给执行器。能够反证的输入应单列为前件不满足，保留原始驱动和证明，避免将其计为规约实现的失败。

## 默认命令的加深策略

[正式 CLI 重放](../paper/evidence/sharing-cli.json)独立选取上版全部 12 个循环受限输入，用 `run --main` 重新捕获入口。若各路已通过或触及循环上限，且所有触顶分支的首轮时间乘 32 都在单次执行时限内，则在同一入口将上限从 64 提至 2,048。保存首次推得的变量、类型、规约和调用者帧，核对前后环境，整体采用第二次的双路结果。显式指定 `--loop-unroll-limit` 即可固定上限。12 个输入首轮均未决，重试的 6 个均通过，其余 6 个保留未决。六个作业含首次检查共耗时 114.76 秒。

主实验另做[统一加深](../paper/evidence/sharing-depth.json)和[按耗时选择](../paper/evidence/sharing-scheduled.json)两项对照。两项均重新执行 C 驱动，核对源码、驱动与入口摘要。相同的调度函数选中 6 个输入。只计追加作业，统一加深合计 533.47 秒，选择性加深合计 47.73 秒。FormalEval 全部示例均有判定的题数从 128/147 变为 132/147。`paired` 和 `paired_after_schedule` 分列。

## 与 Fulminate 对照

[FormalEval 配对](../benchmark/comparison/sharing/formaleval.csv)使用保存的原生 Fulminate、矛盾后件负控和补充配置数据，本轮重新运行 TeSpec。同代码要求去掉注解、空白与预处理指令后，目标签名、函数体和局部辅助定义的 C 记号一致。规约、头文件和整数语义仍可能不同。

| FormalEval | 输入 | 原生 Fulminate 判定 | 补充配置判定 | TeSpec 首轮 | TeSpec 按成本加深 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 有两种规约 | 273 | 80 | 150 | 262 | 264 |
| 同代码 | 209 | 47 | 111 | 200 | 201 |

原生 Fulminate 在同代码输入里有 160 次构建未完成和 2 次异常退出。47 次有判定的调用，双方首轮 46 次一致，加深后 47 次一致。只看 49 次能启动的调用，原生工具各阶段共 28.5 秒，TeSpec 对应的 20 个作业共 246.5 秒，包含双路执行和证明。这是源码到判定的覆盖率对照，构建失败与逻辑 UNKNOWN 分列。

[链接记录](../benchmark/comparison/sharing/links.csv)显示，原生同代码的 25 个链接失败只涉及分配辅助函数。补充配置中，16 次调用的链接日志点名了 QCP 路径上缺失的排序操作，其中 16 次通过两路检查。即使没有可链接实现，TeSpec 仍可检查规约给出的重排关系和所有权。该实验没有比较两种规约语言能否定义排序。

### CN–QCP 的 45 组对照

[逐条配对](../benchmark/comparison/sharing/legacy.csv)中，44 组有合格输入，1 组没有。1,505 对共用 1,493 次 QCP 调用。重新运行后每一行与上版一致。两个工作进程用时从 1,289.68 秒变为 1,236.53 秒。两轮都与其他实验并发。

TeSpec 给出 1,086 个 PASS、390 个 FAIL 和 29 个安全诊断。移植到在用 CN 版本的注解得到 1,093 个 PASS、412 个 FAIL。双方都有规约判定的 1,476 对全部一致。其余 29 对中，移植版 CN 有 7 个 PASS、22 个 FAIL。

[安全复查](../benchmark/comparison/sharing/legacy.json)覆盖 27 个不同的无插桩驱动。UBSan 复现 9 次有符号溢出和 1 次空指针读取，Clang 报告的 1 个未初始化读取涉及 3 对。其余 16 对中地址在 C 执行里有效，但调用者没有相应权限。原生 CN 对这 16 对均报告访问失败。禁止访问时不能假设后续读写合法来换取后件判定。

## 复核与重跑

在仓库根目录运行以下命令。前两项从发布的证据重算实验统计及论文两张主表。最后一项重新检查形式化证明和 PDF。

```sh
python3 paper/scripts/audit-observations.py --series sharing
python3 paper/scripts/check-call-tables.py
bash paper/build-popl.sh
```

从 C 重新生成原始报告时，[输入清单和实验环境](streams.md#复核与重跑)与[上一轮](closure.md#复核与重跑)相同。`$OLD` 是上一轮的原始报告目录，`$OLD.log` 为当时的计时日志。`$NEW`、`$DATA` 和 `$ALL` 使用新目录。`$CN` 保存 Fulminate 原始执行及负控，`$FORMAL_EVAL` 为题库根目录。原始报告需要保留驱动、编译依赖及证明脚本。请使用可信的本地报告。`$OLD` 对应 `closure` 的全量运行。复编旧证明时，工具会在当前环境运行本地保存的证明脚本。重试和共享对照单独保存，不修改主实验的报告。

```sh
set -eu
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
b=tools/benchmark
ev="$DATA/paper/evidence"
tables="$DATA/benchmark/comparison/sharing"
mkdir -p "$ev" "$tables"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series sharing --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series sharing "$OLD" "$NEW" "$DATA"
done
python3 - "$ev/sharing-reverse.csv" "$QCP" "$FE" "$DATA" <<'PYDATA'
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
  python3 "$b/automation.py" "$NEW" "$DATA" --series sharing --repeat "$DATA/repeat"
else
  python3 "$b/automation.py" "$NEW" "$DATA" --series sharing
fi
python3 "$b/paired_admissions.py" "$NEW" "$ev/sharing-admissions.json"
python3 "$b/binding_evidence.py" "$NEW" "$DATA" --series sharing
python3 "$b/receipt_replay.py" "$OLD" "$NEW" "$ev/sharing-reverse.csv" "$ev/sharing-replay.json"
python3 "$b/paired_requests.py" "$NEW" "$ev/sharing-requests.json"
python3 "$b/cli_depth.py" "$OLD" paper/evidence/closure-depth.json "$DATA/cli"
cp "$DATA/cli/cli.json" "$ev/sharing-cli.json"
python3 "$b/effect_reuse.py" "$DATA/cost.json" --qcp "$QCP" --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" --paired-requests --proof-ms 20000 \
  --tasks fe/p100_make_a_pile fe/p121_solutions fe/p124_valid_date qcp/479 qcp/469 qcp/769
cp "$DATA/cost.json" "$ev/sharing-cost.json"
python3 "$b/definition_reuse.py" "$NEW" "$ev/sharing-definitions.json"
python3 "$b/ground_rejections.py" "$NEW" "$ev/sharing-rejections.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/sharing-callbacks.json"
for trial in scheduled depth; do
  flag=
  if [ "$trial" = scheduled ]; then flag=--fit-timeout; fi
  python3 "$b/depth_study.py" "$DATA/$trial" --retry-from "$NEW" --qcp "$QCP" \
    --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" $flag
  cp "$DATA/$trial/depth.json" "$ev/sharing-$trial.json"
done
python3 "$b/driver_panel.py" --data "$DATA" --series sharing
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series sharing --data "$DATA"
```
