# 怎样让同一次 C 调用的两路检查都完成

[765 个具体 C 入口](../paper/evidence/views-c-main.csv) · [398 条 QCP](../regression/qcp-398/views.csv) · [147 题 FormalEval](../benchmark/formaleval/views.csv) · [统计和时间](../paper/evidence/views.json) · [论文](../paper/popl.pdf)

本轮让 6 个已有 inline 成功记录的 QCP 输入通过了 modular。首轮联合判定从 678 增至 **684**。按成本选择循环加深后，从 684 增至 **690**。原有的 7 个失败不变。没有发现新的可确认规约缺陷。

## 固定入口的前后对比

从 C `main` 到目标调用处捕获实参、指针关系和初态。实验不提供答案、归档逻辑绑定或类型提示。inline 进入可用的函数体，在每个实际到达的循环头观察不变式，遇到仅有声明的函数时构造一个合法出口。modular 在调用处使用规约，检查普通断言和循环归纳义务，并对所选入口下允许的所有后继检查调用者。两路都通过才报告 PASS。已确认的反例可以给出 FAIL。所有数字都在交互式兜底之前统计。

表中各格为**通过 / 失败 / 入口不满足前件 / 未决**。判定率的分子是通过和失败，分母包含全部输入。确认出口要求得到 inline 的返回与终态，且所有外部调用效果均通过检查。

| 语料 | 版本 | 确认出口 | inline | modular | 联合首轮 | 联合加深后 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| QCP | 上版 | 373 | 351 / 6 / 0 / 41 | 338 / 5 / 0 / 55 | 335 / 7 / 0 / 56 | 335 / 7 / 0 / 56 |
| QCP | 本版 | 373 | 352 / 6 / 0 / 40 | 344 / 5 / 0 / 49 | 341 / 7 / 0 / 50 | 341 / 7 / 0 / 50 |
| FormalEval | 上版 | 337 | 337 / 0 / 5 / 25 | 336 / 0 / 5 / 26 | 336 / 0 / 5 / 26 | 342 / 0 / 5 / 20 |
| FormalEval | 本版 | 337 | 337 / 0 / 5 / 25 | 336 / 0 / 5 / 26 | 336 / 0 / 5 / 26 | 342 / 0 / 5 / 20 |
| 合计 | 上版 | 710 | 688 / 6 / 5 / 66 | 674 / 5 / 5 / 81 | 671 / 7 / 5 / 82 | 677 / 7 / 5 / 76 |
| 合计 | 本版 | 710 | 689 / 6 / 5 / 65 | 680 / 5 / 5 / 75 | 677 / 7 / 5 / 76 | 683 / 7 / 5 / 70 |

所有源码、主函数、入口摘要都相同。710 个共同出口的返回值和终态内存逐项相同。首轮判定率从 88.63% 提升到 89.41%，选择性加深后从 89.41% 提升到 90.20%。首轮 76 个未决中，26 个已有确认出口。FormalEval 的整题判定数保持 131/147，加深后为 135/147。另有 5 个示例被[证明不满足前件](../paper/evidence/views-rejections.json)。

主计时沿用 761 个直接捕获的驱动，另 4 个函数指针入口用相同数值表示回调。表中这 4 项取自单独运行的[实际回调 C 驱动](../paper/evidence/views-callbacks.json)，两种表示下都未决。三个缺少目标函数规约，一个缺少逻辑解释。六个已有外部函数体沿用原配置。

## 外部调用

在最初遇到外部声明而停止的 169 个输入上，两版均 **169/169 双路通过**。71 道题共触发 435 次外部调用。322 次在调用处闭合，43 次需确认借用，3 次需证明前件，其余 67 次需证明后件守卫。最后一类还包含 16 次借用和 6 次前件检查。一个调用可能有多项义务。

[混合效果复查](../paper/evidence/views-transfers.json)保留了三个需要同时处理写入、借用和符号输出关系的输入。[负控](../paper/evidence/views-controls.json)各截短一列逻辑输出。返回值、终态内存和其余 75 条 VC 的通过结果不变，三个候选都未获接受。Rocq 分别证明了三个守卫的否定。拒绝候选不能单独说明调用者有错。

## 哪一项改动让读取可以通过

取上版 modular 报告停止原因为 `unresolved_read_permission` 的所有 C 输入，固定源码、驱动、入口、逻辑绑定、运行库及预算。两次全量运行给出对角线。另两组只在该子集上用一个工作进程重跑，比较判定，不用它们推算提速。[逐输入交叉实验及证明摘要](../paper/evidence/views-factorial.json)保留两个执行器和两套证明代码的哈希。

| 资源转移 | 证明搜索 | modular 到达返回点 | 双路通过 |
| --- | --- | ---: | ---: |
| 上版 | 上版 | 0 / 8 | 0 / 8 |
| 上版 | 本版 | 0 / 8 | 0 / 8 |
| 本版 | 上版 | 7 / 8 | 0 / 8 |
| 本版 | 本版 | 7 / 8 | 6 / 8 |

只改证明搜索时，执行器在读内存之前就停了。只改资源转移时，执行器能推出新的空间断言，但还欠循环和返回条件的证明。新执行器上能到达返回点的 7 个输入，在两套搜索策略下都生成相同的原始 VC、目标文件和定义上下文。

6 个新增通过的 modular 分支共 59 个证明目标。QCP 原生解决 21 个，Rocq 核验 37 个，另 1 个由 SMT 判为反例查询不可满足，保留 `NOT_CHECKED`。旧搜索还未解决的 36 个目标包括 14 个堆蕴涵、8 个局部蕴涵和 14 个返回条件，全部获得 Rocq 核验。不能将 59 个目标都算成 Rocq 证明。

### 一个可以直接复查的 C 入口

[示例](../examples/local-transfer/client.c)调用 `save(p, 7)`，然后读取 `*p + *q`。[驱动](../examples/local-transfer/main.c)把两个单元初始化为 0 和 9。绑定器从后一个单元反推 `n = 9`。inline 进入 `save`，从只有声明的 `put` 推导写入 7，实际返回 16。modular 在返回到调用者时只知道 `saved(p, 7)` 和原帧 `q ↦ 9`。要完成下一次读取，必须证明局部蕴涵的前件适用，并从[定义](../examples/local-transfer/Saved.v)证明它允许读取第一个单元。

```sh
python3 -m spectest run examples/local-transfer/client.c --function client \
  --main examples/local-transfer/main.c -I QCP_examples/QCP_demos_human \
  --output-dir .spectest/local-transfer
```

[规则](../docs/auto.md#局部蕴涵的适用性和后继)保留两个不同的选择。匹配时可以找一个见证和一个子堆。继续证明时必须覆盖这个见证下的每个后件分支，在同一子堆上接回相同的帧。[Rocq 证明](../paper/theory/LocalImplication.v)给出这种转移、放弃匹配后继续沿用原状态，以及有限次组合的可靠性。证明假定作用域和分支已正确解析。C 匹配器和 VC 生成器仍在可信边界内。

[分支负控](../tests/test_which_implies_transfer.py)让后件允许单元中存放 7 或 8。第一项足以证明局部蕴涵，但第二项不能推出原来的返回条件。modular 保留两个返回目标，后一个失败。inline 的实际结果仍是 16。这里失败的是一种抽象描述对后续证明的支持，不能据此报告真实 C 执行返回了 17。

## 剩下的 70 个 UNKNOWN

[分支记录](../paper/evidence/views-automation.json)只统计选择性加深后仍未决的分支。一个输入有两条未决分支时只占一行。其他分支的成功和入口证明均不算未决分支已提交的原始 VC。

| 首要障碍 | [上版](segments.md) | 本版 | 下一步 |
| --- | ---: | ---: | --- |
| 未决分支未向 Auto 提交原始 VC | 51 | 44 | 保留每个调用帧上已证的绑定、权限和最早丢失它们的位置 |
| 执行受阻和证明未完成并存 | 2 | 3 | 分开记录两个阻断位置 |
| 仅剩原始证明义务 | 23 | 23 | 合并同一输入下生成见证的工作，各目标分别验证 |

44 个未提交的输入中，13 个已有 59 条尚未解决的原始 VC，包括 35 条堆蕴涵、11 个返回条件、11 条局部求解义务和 2 条局部蕴涵。重新启动证明器无法补上缺失的执行状态。此前卡在读取的 8 个输入中，35 需要循环前后的写权限证明，350 还要在两个回边和两个返回条件中推演同一个抽象关系。这两个阻断出现在不同阶段。

**优先恢复函数体需要的绑定。** 9 个 inline 分支报告 `inline_unbound_annotation`，但都已经从 C 入口执行到返回。对照同一函数的不同契约，3 个体侧注解引用未由所选契约直接给出的归纳值，另 6 个引用一个关系。6 条直接在本函数中暴露差异，3 条还经过内联调用。日志只记录最后一次受限原因，无法据此确定最早缺少的见证。可以在冻结的调用入口上由谓词的存在量词或抽象关系的像提出体侧见证，核验它满足函数体使用的前件，再按调用帧和绑定标识跨迭代复用。原先选定的出口条件仍须检查。

**以完成一次联合判定为调度单位。** 23 个仅缺证明的输入共有 345 条[未决 VC](../paper/evidence/views-reverse.csv)。最大一组有 123 条，最小五组共 18 条。固定其余结果，证明所有堆蕴涵至多增加 6 个通过，加入返回条件后上界为 13，再加入局部求解或安全义务可达 17。这里估算的是完整通过所需的工作。找到一条有可达性证据的反例也可能直接给出失败。

[缺失解释实验](../paper/evidence/views-extern-sensitivity.json)改变 18 个目标所依赖的未定义数学函数，在其中 2 个目标上由 Rocq 证明了相反的结论。这种情况下需提供独立解释或证明结论与解释无关。

## 时间用在哪里

两次全量运行都使用 Apple M5 Pro 和 3 个主工作进程。墙钟从 1,570.65 秒增至 1,582.16 秒，增加 0.73%。含子进程的 CPU 时间从 6,400.44 秒增至 6,509.41 秒，增加 1.70%。每分钟判定 25.90 和 25.94 个输入。存在并行负载，不能从单次整轮的差值推出稳定加速。

8 个原先读权限不足的作业现在可以继续生成和验证义务，作业耗时之和从 124.84 秒增至 192.20 秒。其余 537 个作业从 4,494.49 秒降至 4,462.04 秒。作业并行，耗时之和不能等同墙钟。

- [定向加深](../paper/evidence/views-scheduled.json)只重试 6 个输入，作业耗时之和 35.48 秒，6 个均通过。[统一加深](../paper/evidence/views-depth.json)重试 12 个输入，用时合计 502.90 秒。这两种重试独立于首轮计时。
- [定义缓存](../paper/evidence/views-definitions.json)将 1,488 个请求的解析次数从 1,409 降到 176，节省约 0.40 秒。[依赖前缀复用](../paper/evidence/views-prefix.json)将编译次数从 30 降至 22，墙钟中位数从 16.04 秒降至 12.17 秒。
- 在直接捕获的 761 个输入上，[796 次入口证明请求](../paper/evidence/views-admissions.json)编译了 398 次。入口之后，[876 次原始证明请求和 326 次成功的目标转换](../paper/evidence/views-requests.json)分别复用 113 次和 71 次。
- [独立复用实验](../paper/evidence/views-cost.json)在两个语料库各取 3 个通过作业，覆盖 11 个输入。按关、开、开、关启动独立进程。目标编译从 48 次降到 36 次，省下 6 次证明、4 次成功转换和 2 次有明确失败位置的只读转换。每次省下的编译都能匹配源摘要、原始编译记录和退出码。CPU 中位数从 108.50 秒降至 95.19 秒，墙钟中位数从 79.55 秒降至 77.24 秒。

**计时波动会改变未决义务数量。** 第 480 条的 inline 本轮通过，modular 有一个此前可证的目标未决。串行重放恢复这个目标，整条仍未决。第 581 条的 modular 在入口证明后执行超时。单独重跑到达出口，仍有 32 个目标未决。首轮保留原结果。不能把未提交的 VC 计作已证明。

## 与 Fulminate 对照

FormalEval 里有 110 题、273 个输入同时提供 CN 和 QCP 规约。其中 82 题、209 个输入的 C 函数签名、函数体和本地辅助函数在去除注解等内容后相同。比较时还核对实参、对象范围和指针关系。两种规约与机器算术语义可能有差异。[逐项对照表](../benchmark/comparison/views/formaleval.csv)分开记录原生工具链和补充配置。

| 输入 | 原生 Fulminate 判定 | 补充配置判定 | TeSpec 首轮判定 | TeSpec 加深后判定 | 加深后入口排除 / 未决 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 两份规约，共 273 个 | 80 | 150 | 266 | 268 | 5 / 0 |
| 其中 C 代码相同的 209 个 | 47 | 111 | 204 | 205 | 4 / 0 |

本轮沿用[上版原生复跑](../paper/evidence/segments-native.json)的记录。该实验覆盖 273 个输入和对应的 273 个矛盾后件负控，546 项结果与原记录逐一相同。在相同 C 代码上，原生工具有 160 次在构建阶段停下，2 次异常退出。双方首轮共同判定的 46 项全部一致，加深后 47 项全部一致。只看能启动的 49 次，原生复跑各阶段合计 25.38 秒，其中实际执行 14.84 秒。本轮 TeSpec 对应 20 个作业合计 178.00 秒，含两路执行和证明。能启动的输入上，原生运行时检查更快。

[链接记录](../benchmark/comparison/views/links.csv)显示，相同代码中原生链接缺少分配函数的 25 次调用，以及补充配置仍未能链接的 82 次，TeSpec 都能从声明出发通过两路检查。这两个集合可能重叠。补充配置推断部分整数逻辑实参并修复生成文件。它与 TeSpec 首轮共同判定 110 项，其中 106 项一致。4 项分歧涉及 CN 对循环局部变量的地址登记与撤销，修复相应检查代码后均通过。

这里能直接验证的能力是，在没有可链接实现的情况下，仍能用逻辑关系表达输出、恢复借用并检查调用者。构建失败的数量不能衡量一种逻辑能表达多少性质。含两个存在量化序列的排序规约正好展示了差别，inline 可以选一组值来完成执行，modular 必须处理所有许可的值。

### 45 组 CN–QCP 对照

[逐对结果](../benchmark/comparison/views/legacy.csv)中，1,561 对里有 1,505 对符合比较条件，涉及 44 组，对应 1,493 次不同的 QCP 调用。原生 Fulminate 启动 372 次。移植到当前 CN 工具链后，Fulminate 给出 1,093 个通过和 412 个失败。TeSpec 给出 1,086 个通过、390 个失败，双方 1,476 个共同判定逐项相同。另有 29 对 TeSpec 报告执行安全问题，移植版仍给出规约判定。按能否取得规约结论计，移植版覆盖更广。

[安全复查](../benchmark/comparison/views/legacy.json)识别出 9 次有符号溢出、1 次空指针读取、3 次未初始化读取。其余 [16 对](../benchmark/comparison/views/access.json)的前件只授予空堆，访问的内存仍归调用者持有。恢复原来的前件，16 个后件均失败。再恢复原来的后件，16 个均通过。安全诊断、构建失败、逻辑未决和规约失败分别统计。上述 29 对的 TeSpec 原始状态为 `CRASH`，不计 UNKNOWN，也不计为已判定的规约。

## 复核与重跑

执行器源码版本为 sac `tespec` 的 `d31ec518d859b206798da3b9011385329865a1ce`，SMT 子模块为 `2cb25d2e32f48a069cac28c4b1942fc8c756ab65`。主实验使用 macOS arm64，SHA-256 为 `1d0fc240c66ae3aa04dba8443a7b23c0248521717e5f6dbccb629a5fa514ccf0`。[随仓库分发的 Linux x86-64 版](../bin/tespec-symexec.build.json)来自相同源码，SHA-256 为 `b70d546344655d9866f4f8533370d4966656a6f1efe06ad47573d8e01e3dfbd0`。跨平台复查覆盖局部蕴涵的八项测试和合成守卫的六种组合。全量计时仅对应主实验平台。

在仓库根目录，前两条命令核对逐项证据和论文主表，第三条重检 Rocq 证明并排版。

```sh
python3 paper/scripts/audit-observations.py --series views
python3 paper/scripts/check-call-tables.py
bash paper/build-popl.sh
```

如需从 C 重新执行，[输入清单和实验环境](streams.md#复核与重跑)与[上一轮](segments.md#复核与重跑)相同。`$OLD` 是上一轮的原始报告目录，`$OLD.log` 为当时的计时日志。`$NEW`、`$DATA` 和 `$ALL` 使用新目录。`$CN` 保存 Fulminate 原始执行及负控，`$FORMAL_EVAL` 为题库根目录。启用与原始报告相同的 Fulminate 工具环境。原始报告需要保留驱动、编译依赖及证明脚本。请使用可信的本地报告。`OLD` 对应 `segments` 的全量运行。重试和解释依赖实验单独保存，不修改主实验的报告。

```sh
set -eu
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
b=tools/benchmark
ev="$DATA/paper/evidence"
tables="$DATA/benchmark/comparison/views"
mkdir -p "$ev" "$tables"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series views --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series views "$OLD" "$NEW" "$DATA"
done
python3 - "$ev/views-reverse.csv" "$QCP" "$FE" "$DATA" <<'PYDATA'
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
  python3 "$b/automation.py" "$NEW" "$DATA" --series views --repeat "$DATA/repeat"
else
  python3 "$b/automation.py" "$NEW" "$DATA" --series views
fi
python3 "$b/transfer_evidence.py" "$NEW" paper/evidence/covers-projection.json "$ev/views-transfers.json"
python3 "$b/column_controls.py" "$NEW" "$DATA/negative-columns" --binary "$EXE"
cp "$DATA/negative-columns/controls.json" "$ev/views-controls.json"
python3 "$b/prefix_replay.py" "$NEW" "$ev/views-prefix.json"
python3 "$b/paired_admissions.py" "$NEW" "$ev/views-admissions.json"
python3 "$b/binding_evidence.py" "$NEW" "$DATA" --series views
python3 "$b/paired_requests.py" "$NEW" "$ev/views-requests.json"
python3 "$b/extern_sensitivity.py" "$NEW" "$ev/views-reverse.csv" "$ev/views-extern-sensitivity.json"
python3 "$b/effect_reuse.py" "$ev/views-cost.json" --qcp "$QCP" --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" --paired-requests --proof-ms 20000 \
  --tasks fe/p100_make_a_pile fe/p121_solutions fe/p124_valid_date qcp/479 qcp/469 qcp/769
mv "$ev/views-cost" "$DATA/reuse-raw"
python3 "$b/definition_reuse.py" "$NEW" "$ev/views-definitions.json"
python3 "$b/ground_rejections.py" "$NEW" "$ev/views-rejections.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/views-callbacks.json"
for trial in scheduled depth; do
  flag=
  if [ "$trial" = scheduled ]; then flag=--fit-timeout; fi
  python3 "$b/depth_study.py" "$DATA/$trial" --retry-from "$NEW" --qcp "$QCP" \
    --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" $flag
  cp "$DATA/$trial/depth.json" "$ev/views-$trial.json"
done
python3 "$b/cli_depth.py" "$NEW" "$ev/views-depth.json" "$DATA/cli"
cp "$DATA/cli/cli.json" "$ev/views-cli.json"
python3 "$b/driver_panel.py" --data "$DATA" --series views
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 "$b/closed_projection.py" "$NEW" "$ev/views-projection.json"
python3 "$b/access_audit.py" "$ALL" --panel "$tables/legacy.csv" \
  --controls "$DATA/controls" --output "$tables/access.json"
# 从前版读权限阻塞记录导出整个作业。OLD_EXE 指向前版同平台执行器。
ab="$DATA/local-transfer"
mkdir -p "$ab/baseline"
git rev-parse fef45a0a19 > "$ab/head"
git archive fef45a0a19 spectest tools runtime | tar -xf - -C "$ab/baseline"
python3 - "$QCP" "$ab/subset.json" <<'PYDATA'
import csv, json, sys
from pathlib import Path
before = csv.DictReader(open("paper/evidence/segments-c-main.csv"))
wanted = {r["task"] for r in before if r["suite"] == "qcp" and
          r["modular_reason"] == "unresolved_read_permission"}
jobs = [j for j in json.load(open(sys.argv[1])) if str(j["id"]) in wanted]
assert len(wanted) == len(jobs) > 0
Path(sys.argv[2]).write_text(json.dumps(jobs, indent=2) + "\n")
PYDATA
python3 "$ab/baseline/tools/benchmark/main_study.py" "$ab/matching" \
  --qcp "$ab/subset.json" --without-hints --callback-fallback --workers 1 \
  --binary "$EXE" --runtime "$RUNTIME"
python3 "$b/main_study.py" "$ab/proof" --qcp "$ab/subset.json" \
  --without-hints --callback-fallback --workers 1 --binary "$OLD_EXE" --runtime "$RUNTIME"
python3 "$b/view_evidence.py" "$OLD" "$ab/proof" "$ab/matching" "$NEW" \
  "$ev/views-factorial.json"
python3 paper/scripts/audit-observations.py --series views --data "$DATA"
python3 paper/scripts/check-call-tables.py --data "$DATA"
```
