# 哪些改动能让一次 C 调用自动得到规约判定

[765 个 C 入口](../paper/evidence/segments-c-main.csv) · [398 条 QCP](../regression/qcp-398/segments.csv) · [147 题 FormalEval](../benchmark/formaleval/segments.csv) · [统计与时间](../paper/evidence/segments.json) · [论文](../paper/popl.pdf)

与[上版](covers.md)相比，首轮判定从 675 增到 **678**，选择性加深后从 681 增到 **684**。新增的是同一道 FormalEval 题的 3 次调用。它们需要同时证明可改写内存、借用资源和符号输出之间的关系。原先 7 个规约失败不变，没有新增确认的规约缺陷。

最早因外部函数没有可用具体结果而阻塞的 169 个输入来自 71 道题。本轮和上轮的双路通过数均为 **169/169**。这些输入共触发 435 次外部调用，其中 322 次局部闭合，43 次需确认借用，3 次需前件证明，67 次需后件守卫。最后一类中还有 16 次需确认借用，6 次需前件证明。本轮新增的 3 次判定在该组之外。

## 固定输入对比

从 C `main` 捕获实参、别名和初态内存。不提供题目答案、归档逻辑绑定或类型提示。inline 跟随可用的实现，逐轮观察实际到达的循环不变式。对于只有声明的调用，它要构造一个合法后继。modular 检查调用边界、断言和循环归纳义务，覆盖所选入口下的所有合法后继。两路全过才算通过，确认的失败独立计入。判定率只计 PASS 和 FAIL，分母保留全部输入。以下各格依次为 **通过 / 失败 / 入口不满足前件 / 未决**，不含 ITP。

| 语料 | 版本 | 确认出口 | inline | modular | 联合首轮 | 联合加深后 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| QCP | 上版 | 373 | 351 / 6 / 0 / 41 | 338 / 5 / 0 / 55 | 335 / 7 / 0 / 56 | 335 / 7 / 0 / 56 |
| QCP | 本版 | 373 | 351 / 6 / 0 / 41 | 338 / 5 / 0 / 55 | 335 / 7 / 0 / 56 | 335 / 7 / 0 / 56 |
| FormalEval | 上版 | 334 | 334 / 0 / 5 / 28 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 339 / 0 / 5 / 23 |
| FormalEval | 本版 | 337 | 337 / 0 / 5 / 25 | 336 / 0 / 5 / 26 | 336 / 0 / 5 / 26 | 342 / 0 / 5 / 20 |
| 合计 | 上版 | 707 | 685 / 6 / 5 / 69 | 671 / 5 / 5 / 84 | 668 / 7 / 5 / 85 | 674 / 7 / 5 / 79 |
| 合计 | 本版 | 710 | 688 / 6 / 5 / 66 | 674 / 5 / 5 / 81 | 671 / 7 / 5 / 82 | 677 / 7 / 5 / 76 |

765 次调用的源码、主函数和入口摘要逐一相同。707 个共同出口的返回值、终态内存也相同。首轮 82 个未决中有 32 个已确认出口。FormalEval 的 367 个示例分属 147 题，整题全部示例获得规约判定的从 130 题增到 131 题，加深后从 134 题增到 135 题。另有 5 个示例被[证明不满足前件](../paper/evidence/segments-rejections.json)。

主计时沿用 761 个直接捕获的驱动，另 4 个函数指针入口使用同值的数值回调。上表把这 4 项换成[实际回调的 C 驱动](../paper/evidence/segments-callbacks.json)复跑结果。两种表示下这 4 项都未决。三个缺少目标函数的规约，一个缺少逻辑解释。六个已有外部函数体沿用原配置。

## 为什么 3 个输入需要同时解决两种问题

同一个 C 指针数组可以有两层含义。调用者关心最终读到的内容是否满足顺序关系，外部函数还要保证写回的指针拥有可读资源。两个不同地址可能存放相同的内容。即使知道了内容的唯一顺序，也无法据此确定地址顺序。

[上一轮实验](../paper/evidence/covers-projection.json)已经能在 3 个输入上找到通过纯条件的序列。它仍然无法证明调用者有权把这些对象交给被调函数，也无法说明其他合法结果能否满足调用者的后件。这次把同一组逻辑见证同时用到资源匹配、外部调用的后件和调用者的延续中。

1. **先证入口**。从已读出的关系列中按位置补全逻辑值。一次性证明调用前堆满足完整的前件和保留帧，确定可改写的单元和要归还的借用资源。分别找到两个可能互相矛盾的堆分解不足以完成这一步。
2. **inline 找一个合法结果**。给相关的列同时换行，检查结果、更新的单元和原样归还的借用，再独立检查完整纯后件。三次搜索分别在 1、2、24 个候选中选中第 1、1、12 个。
3. **modular 覆盖许可的结果**。保留符号输出，沿规约给出的逐行关系推导调用者可见的值。已知值的排列关系可以传到映射后的序列上。重复值出现时，仍不能断定指针也是同一个排列。

[正例](../paper/evidence/segments-transfers.json)来自 FormalEval 同一道题的三个不同输入。两路共生成 164 条 VC，其中转交 Auto 的 48 条全部获得内核核验，另列出其中 6 个调用前件、3 个具体出口守卫和 6 个调用者返回条件的证明摘要。作为[负控](../paper/evidence/segments-controls.json)，每次只删掉候选输出中一列的最后一行。入口、返回值和终态内存保持一致，另 75 条 VC 仍通过。三个被改动的候选均未获接受，Rocq 独立证明相应守卫的否定。错误候选不构成调用者的反例，因此整体结果为 UNKNOWN。

[形式化规则](../paper/theory/MixedTransfer.v)证明一次匹配下可写、借用和保留部分如何组合。它要求给出合法的空间分解和后件证明。[搜索器](auto.md#调用同时借用和改写内存时)有列数、嵌套深度和候选预算限制。规则没有假定搜索总能成功。

## 剩下的 76 个输入应该先解决什么

[逐分支记录](../paper/evidence/segments-automation.json)与[未决 VC](../paper/evidence/segments-reverse.csv)都按同一入口合并。只看选择性加深后仍未决的分支。已通过的另一分支、入口证明和单独的诊断复跑都不算这些分支的求解尝试。

| 剩余工作 | 输入数 | 优先动作 |
| --- | ---: | --- |
| 未决分支未提交原始 VC 给 Auto | 51 | 先把入口、权限和注解的证据传到下一步 |
| 一路等待证明，另一路仍受执行阻碍 | 2 | 保留两路各自的义务和失败位置 |
| 两路执行均已推进到只差证明 | 23 | 按整组未决义务选择求解策略 |

**首先恢复空间后继。** 51 个输入中有 20 个已经产生共 80 条未决 VC，其中有 49 条堆蕴涵、11 条返回条件、11 条局部求解义务和 9 条局部蕴涵。8 个 modular 分支在读权限上停下，最后一条未决 VC 都是没有分配证明根的 `which_implies`。其中 7 个的 inline 已通过。这 7 个输入在局部蕴涵之前另有 14 条堆蕴涵未决。

当前执行器在副本上检查局部蕴涵后丢弃了展开后的资源视图。下一步应复用 QCP 的局部蕴涵转移。先匹配前件和剩余帧，分开生成适用性与蕴涵证明，给局部存在量词分配新变量。modular 中对所有分支保留有证明义务约束的后继，inline 继续观察实际堆。未证明的转移不能授予访问权限。恢复一次读取后，后续证明仍可能失败。

**按输入组织证明。** 23 个输入共剩 413 条 VC。最大一组占 123 条，最小五组合计 22 条，其中 20 条在 modular。固定其余结果，单独证明全部 369 条堆蕴涵，至多新增 3 个通过。加上返回条件，上界为 10 个。再加上局部求解义务，上界为 17 个。单补 48 条超时，新增为零。连同 100 条未调度义务全部补齐，也至多新增 1 个通过。反证一条可达的原始义务可能直接得到失败判定。

因此调度可以先找同一输入中多个目标共享的关系、见证和空间分解，估计单位时间能完成多少次双路判定。候选可以跨目标传递，每个目标仍独立验证。对[18 个缺少函数解释的目标](../paper/evidence/segments-extern-sensitivity.json)尝试改变解释，Rocq 在其中两个目标上证明了相反的答案。这类目标需要补足语义信息。单纯延长求解时间无法确定唯一答案。

## 运行效率

首轮使用同一台 Apple M5 Pro、三个工作进程。墙钟从 1,636.79 秒降至 1,570.65 秒，缩短 4.0%。含子进程的 CPU 时间从 6,555.03 秒降至 6,400.44 秒，减少 2.4%。每分钟得到的判定从 24.74 增至 25.90。期间有并行实验，整轮差值包含机器负载影响。同一条原始 VC 在上版通过、本轮未决的有两条，都来自 QCP 591。单独重跑两条都恢复，但该输入仍未决。保留首轮结果。

- [选择性加深](../paper/evidence/segments-scheduled.json)按首轮停止原因和时间挑出 6 个输入，合计作业耗时 43.42 秒，全部通过。[统一加深](../paper/evidence/segments-depth.json)重跑 12 个，合计 527.87 秒，恢复的是同样 6 个。两种重试独立计时。
- [定义缓存](../paper/evidence/segments-definitions.json)在 1,481 个请求上把解析次数从 1,399 降到 176。节省墙钟 0.25 秒。[依赖前缀复用](../paper/evidence/segments-prefix.json)把编译次数从 30 降至 22，墙钟中位数从 14.85 秒降至 11.39 秒。
- 在直接捕获的 761 个输入上，[796 次入口证明请求](../paper/evidence/segments-admissions.json)只编译了 398 次。入口之后，[867 次证明请求和 326 次成功的目标转换](../paper/evidence/segments-requests.json)分别复用 113 次和 71 次。
- [独立开关实验](../paper/evidence/segments-cost.json)从两组语料各选三个通过作业，共 11 个输入。四次独立进程按关、开、开、关运行。每轮目标编译由 48 次降到 36 次，少编译 6 个证明、4 个成功转换、2 个定位明确的只读转换拒绝。逐项核对源码摘要和退出码，判定相同。CPU 中位数从 105.62 秒降到 90.08 秒，墙钟中位数从 76.20 秒降到 70.96 秒。超时和失败的证明仍允许重试。

## 与 Fulminate 对照

FormalEval 里有 110 题、273 个输入同时提供 CN 和 QCP 规约。其中 82 题、209 个输入的 C 函数签名、函数体和本地辅助函数在去除注解等内容后相同。比较时还核对实参、对象范围和指针关系。两种规约与机器算术语义可能有差异。[逐项对照表](../benchmark/comparison/segments/formaleval.csv)分开记录原生工具链和补充配置。

| 输入 | 原生 Fulminate 判定 | 补充配置判定 | TeSpec 首轮判定 | TeSpec 加深后判定 | 加深后入口排除 / 未决 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 两份规约，共 273 个 | 80 | 150 | 266 | 268 | 5 / 0 |
| 其中 C 代码相同的 209 个 | 47 | 111 | 204 | 205 | 4 / 0 |

[原生复跑](../paper/evidence/segments-native.json)重新执行 273 个输入和对应的 273 个矛盾后件负控，546 项结果与原记录逐一相同。在相同 C 代码上，原生工具有 160 次在构建阶段停下，2 次异常退出。双方首轮共同判定的 46 项全部一致，加深后 47 项全部一致。只看能启动的 49 次，原生复跑各阶段合计 25.38 秒，其中实际执行 14.84 秒。TeSpec 对应 20 个作业合计 178.13 秒，含两路执行和证明。能启动的输入上，原生运行时检查更快。

[链接记录](../benchmark/comparison/segments/links.csv)显示，相同代码中原生链接缺少分配函数的 25 次调用，以及补充配置仍未能链接的 82 次，TeSpec 都能从声明出发通过两路检查。这两个集合可能重叠。补充配置推断部分整数逻辑实参并修复生成文件。它与 TeSpec 首轮共同判定 110 项，其中 106 项一致。4 项分歧涉及 CN 对循环局部变量的地址登记与撤销，修复相应检查代码后均通过。

这里能直接验证的能力是，在没有可链接实现的情况下，仍能用逻辑关系表达输出、恢复借用并检查调用者。构建失败的数量不能衡量一种逻辑能表达多少性质。含两个存在量化序列的排序规约正好展示了差别，inline 可以选一组值来完成执行，modular 必须处理所有许可的值。

### 45 组 CN–QCP 对照

[逐对结果](../benchmark/comparison/segments/legacy.csv)中，1,561 对里有 1,505 对符合比较条件，对应 1,493 次不同的 QCP 调用。原生 Fulminate 启动 372 次。移植到当前 CN 工具链后，Fulminate 给出 1,093 个通过和 412 个失败。TeSpec 给出 1,086 个通过、390 个失败，双方 1,476 个共同判定逐项相同。另有 29 对 TeSpec 报告执行安全问题，移植版仍给出规约判定。按能否取得规约结论计，移植版覆盖更广。

[安全复查](../benchmark/comparison/segments/legacy.json)识别出 9 次有符号溢出、1 次空指针读取、3 次未初始化读取。其余 [16 对](../benchmark/comparison/segments/access.json)的前件只授予空堆，访问的内存仍归调用者持有。恢复原来的前件，16 个后件均失败。再恢复原来的后件，16 个均通过。安全诊断、构建失败、逻辑未决和规约失败分别统计。

## 复核与重跑

执行器源码版本为 sac `tespec` 的 `172376c0cb0a790e834ddb88b33b5117c3c789b4`，SMT 子模块为 `2cb25d2e32f48a069cac28c4b1942fc8c756ab65`。主实验使用 macOS arm64，SHA-256 为 `1a645e1fd83538c5f08c714fd9902365035cfd4854f79d4f971a5784e88f0399`。[随仓库分发的 Linux x86-64 版](../bin/tespec-symexec.build.json)来自相同源码，SHA-256 为 `bd405a1307b41ac8126afb6e834431a4f6ea7f419966614e57fbe6d3ce87a2f5`。跨平台复查覆盖合成守卫的六种组合。全量计时仅对应主实验平台。

在仓库根目录，前两条命令核对逐项证据和论文主表，第三条重检 Rocq 证明并排版。

```sh
python3 paper/scripts/audit-observations.py --series segments
python3 paper/scripts/check-call-tables.py
bash paper/build-popl.sh
```

如需从 C 重新执行，[输入清单和实验环境](streams.md#复核与重跑)与[上一轮](covers.md#复核与重跑)相同。`$OLD` 是上一轮的原始报告目录，`$OLD.log` 为当时的计时日志。`$NEW`、`$DATA` 和 `$ALL` 使用新目录。`$CN` 保存 Fulminate 原始执行及负控，`$FORMAL_EVAL` 为题库根目录。启用与原始报告相同的 Fulminate 工具环境。原始报告需要保留驱动、编译依赖及证明脚本。请使用可信的本地报告。`OLD` 对应 `covers` 的全量运行。重试和解释依赖实验单独保存，不修改主实验的报告。

```sh
set -eu
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
b=tools/benchmark
ev="$DATA/paper/evidence"
tables="$DATA/benchmark/comparison/segments"
mkdir -p "$ev" "$tables"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series segments --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series segments "$OLD" "$NEW" "$DATA"
done
python3 - "$ev/segments-reverse.csv" "$QCP" "$FE" "$DATA" <<'PYDATA'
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
  python3 "$b/automation.py" "$NEW" "$DATA" --series segments --repeat "$DATA/repeat"
else
  python3 "$b/automation.py" "$NEW" "$DATA" --series segments
fi
python3 -m tools.benchmark.formaleval_cn "$DATA/native/cn" --root "$FORMAL_EVAL" \
  --receipt "$RECEIPT" --jobs 1
python3 -m tools.benchmark.repeat_native "$CN/fe" "$DATA/native" "$ev/segments-native.json" \
  --receipt "$RECEIPT"
python3 "$b/transfer_evidence.py" "$NEW" paper/evidence/covers-projection.json "$ev/segments-transfers.json"
python3 "$b/column_controls.py" "$NEW" "$DATA/negative-columns" --binary "$EXE"
cp "$DATA/negative-columns/controls.json" "$ev/segments-controls.json"
python3 "$b/prefix_replay.py" "$NEW" "$ev/segments-prefix.json"
python3 "$b/paired_admissions.py" "$NEW" "$ev/segments-admissions.json"
python3 "$b/binding_evidence.py" "$NEW" "$DATA" --series segments
python3 "$b/paired_requests.py" "$NEW" "$ev/segments-requests.json"
python3 "$b/extern_sensitivity.py" "$NEW" "$ev/segments-reverse.csv" "$ev/segments-extern-sensitivity.json"
python3 "$b/effect_reuse.py" "$ev/segments-cost.json" --qcp "$QCP" --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" --paired-requests --proof-ms 20000 \
  --tasks fe/p100_make_a_pile fe/p121_solutions fe/p124_valid_date qcp/479 qcp/469 qcp/769
mv "$ev/segments-cost" "$DATA/reuse-raw"
python3 "$b/definition_reuse.py" "$NEW" "$ev/segments-definitions.json"
python3 "$b/ground_rejections.py" "$NEW" "$ev/segments-rejections.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/segments-callbacks.json"
for trial in scheduled depth; do
  flag=
  if [ "$trial" = scheduled ]; then flag=--fit-timeout; fi
  python3 "$b/depth_study.py" "$DATA/$trial" --retry-from "$NEW" --qcp "$QCP" \
    --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" $flag
  cp "$DATA/$trial/depth.json" "$ev/segments-$trial.json"
done
python3 "$b/cli_depth.py" "$NEW" "$ev/segments-depth.json" "$DATA/cli"
cp "$DATA/cli/cli.json" "$ev/segments-cli.json"
python3 "$b/driver_panel.py" --data "$DATA" --series segments
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 "$b/closed_projection.py" "$NEW" "$ev/segments-projection.json"
python3 "$b/access_audit.py" "$ALL" --panel "$tables/legacy.csv" \
  --controls "$DATA/controls" --output "$tables/access.json"
python3 paper/scripts/audit-observations.py --series segments --data "$DATA"
python3 paper/scripts/check-call-tables.py --data "$DATA"
```
