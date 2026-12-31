# 哪些优化能让一次 C 调用得到结论

[765 个 C main](../paper/evidence/witnesses-c-main.csv) · [398 条 QCP 规约](../regression/qcp-398/witnesses.csv) · [FormalEval 147 题](../benchmark/formaleval/witnesses.csv) · [上轮](observers.md) · [论文](../paper/popl.pdf)

**固定预算下，Auto 联合判定 652/765 个输入（85.23%），比上轮净增 10 个。** 原先在外部声明处停止的 169 个输入继续全部双路通过。这些输入覆盖 71 道题，实际经过 435 次外部调用。最有价值的下一步是让证明复用发生在分支分裂之前，同时把剩余的蕴含式按共同前提组织起来。

## 自动化程度

三元组依次表示 PASS、FAIL 和 UNKNOWN。每个指定规约与输入的组合计一次。最后一行包含在 FormalEval 中。

| C 入口 | 完整退出 | inline | modular | 联合 | 上轮联合未决 |
| --- | ---: | ---: | ---: | ---: | ---: |
| QCP 398 | 373 | 343 / 6 / 49 | 325 / 5 / 68 | 314 / 7 / 77 | 81 |
| FormalEval 367 | 333 | 332 / 0 / 35 | 331 / 0 / 36 | 331 / 0 / 36 | 42 |
| 合计 765 | 706 | 675 / 6 / 84 | 656 / 5 / 104 | 645 / 7 / 113 | 123 |
| 外部调用 169 | 169 | 169 / 0 / 0 | 169 / 0 / 0 | 169 / 0 / 0 | 0 |

[历史同口径对照](../paper/evidence/witnesses.json)使用 761 个普通 C 驱动和 4 个数值回调，后者有一侧 modular 未启动。上表用[另外执行的 4 个真实 C 回调入口](../paper/evidence/witnesses-callbacks.json)替换数值回调。4 个都到达了入口，3 个缺少可用的函数指针规约，1 个缺少逻辑解释，联合结果不变。两次实验共同完成的 689 个输入，返回值和终态内存摘要逐一相同。

- 新增 17 个具体退出。12 个来自关系绑定，其中 3 个还需要续延。7 个 inline 通过，5 个双路通过。另 5 个退出沿用上轮的入口证明，其中 4 个新增双路通过。
- 另有 2 个输入原有完整退出，本轮补齐了证明。最终 11 个 UNKNOWN 变成 PASS，1 个 PASS 因超时变为 UNKNOWN，原有 7 个 FAIL 保留。FormalEval 全部示例可判定的任务从 125 道增至 128 道。
- 169 个外部调用输入中，322 次调用在本地完成，43 次借用并归还资源，3 次单独证明前件，45 次单独证明后件，16 次既借用资源又证明后件，6 次前后件都要证明。无需为这批输入添加函数实现。

## 优先解决哪些 UNKNOWN

[逐路证据](../paper/evidence/witnesses-automation.json)按输入合并。29 个输入只差 modular，11 个只差 inline，73 个两路都有阻碍。54 个已有具体退出，59 个尚未完成退出。解决一个阻碍后仍可能出现下一个。

1. **优先按共同前提证明整组蕴含式。** 40 个输入只剩证明，共 498 个未决查询。40 个全部含蕴含式，21 个同时缺返回证明，只有 1 个输入只差一条 VC。13 个仅有蕴含式，15 个仅有蕴含式和返回证明。优先找这些组里共用的读取权限、前缀分解、递归折叠和纯条件，证明一条带参数的引理，再让每个原始根分别检查实例。按关闭的输入数衡量收益。
2. **在分支展开前证明观察结果。** 最慢的一次 modular 检查生成 887 条 VC，其中 64 条返回义务的结论文本相同、路径条件各异。仅凭结论合并不成立。若调用者只比较返回值和零，先证明关系的所有合法返回值都落在同一侧。只在证明成立时排除另一侧。条件无法统一时保留分支。[逐路耗时与分支记录](../paper/evidence/witnesses-queries.csv)可直接按 `after_auto_ms` 排序。
3. **把绑定冲突与证明超时分开。** FormalEval 还有 16 个输入在 Require 证明处停止，13 次首次证明被拒绝，3 次超时。独立检查已反证其中 5 个绑定，另 11 个仍不确定。对可反证的绑定先换候选。对已确定绑定但仍缺证明的输入，保留最小未解的原始目标，交给 ITP。缺实现、缺规约、缺解释或没有合法入口证据的输入应先补足语义信息。

[上轮未解查询](../paper/evidence/witnesses-vcs.csv)中 455 条相同查询仍未解。[反向检查](../paper/evidence/witnesses-reverse.csv)发现新增的 91 条中，84 条没有可对照的旧查询，7 条此前有证明。其中 6 条本轮超时，1 条证明策略未能闭合目标。相同预算单进程重跑两个含这类超时的作业，6 条都恢复证明。第 590 条恢复通过，第 719 条还有其他未解目标。主表保留首轮结果。

## 时间花在哪里

| 3 个工作进程，含未决成本 | 上轮 | 本轮 |
| --- | ---: | ---: |
| 联合判定率 | 83.92% | 85.23% |
| 墙钟秒数 | 2,278.89 | 2,378.31 |
| CPU 秒数，含子进程 | 7,044.30 | 7,502.17 |
| 每个判定的 CPU 秒数 | 10.97 | 11.51 |

主实验与其他复测有并行时段。总墙钟增加 4.36%，总 CPU 增加 6.50%。最慢的输入上轮在 modular 执行时超时，本轮通过。单是它的证明阶段就用时 1,011.49 秒。这个时间与其他任务有重叠，不能直接从总墙钟中扣除。

[入口证明复用](../paper/evidence/witnesses-admissions.json)在 761 个普通驱动上以 398 次成功编译服务了 796 次有凭证的入口请求。两路均读回并确认了其中 396 对。编译次数不含失败与内部重试。[定义加载重放](../paper/evidence/witnesses-definitions.json)包含 1,473 次请求。32 项缓存把解析次数从 1,384 减至 175，墙钟中位数从 1.48 秒降到 1.22 秒。相同结果下，继续缩短解析时间对端到端成本的影响有限。

**按预算选重跑对象。** 首轮有 12 个输入耗尽循环上限。把上限从 64 增至 2,048，维持原来的超时和调用深度。用每个超限分支的首轮耗时乘以 32 估计代价。只有所有超限分支的估计都不超过 30 秒，且未超限的分支已经通过，才重跑两路。选择前不读取更深展开的结果。规则来自上轮观察，本轮仍用相同题集。

- [统一重跑](../paper/evidence/witnesses-depth.json)用了 522.99 秒。6 个通过，4 个超时，2 个在退出局部数组作用域时未能回收权限。
- [按预算重跑](../paper/evidence/witnesses-scheduled.json)只跑 6 个，用了 54.08 秒，找全相同的 6 个通过。按各作业耗时之和算，额外成本降低 89.66%。单独纳入这一轮可判定 658/765，FormalEval 全部示例通过的任务增至 132 道。两种复测都不覆盖首轮记录。

## 从一个 C 入口得到两路结论

在 wasm32 中执行 `main` 的初始化代码，直到目标调用。捕获实参和内存后，QCP 对目标函数生成 VC。两路复用同一入口。inline 展开有实现的被调函数，在每次实际到达循环头时检查不变式并保留当前状态，忽略普通断言。modular 使用被调函数规约，检查普通断言与循环归纳义务。联合通过需要两路通过和可信的 inline 退出。单路提供可达的反例就能判联合失败。实验移除归档逻辑绑定和类型提示，保留 6 个原来就给定的外部函数体，统计 Auto 的首轮结果，关闭 ITP。

### 调用点怎样确定逻辑值

- **先确定能读写哪一段。** 按元素类型把指针偏移转为字节偏移。合并连续区间时，保留已有的符号前缀，用同类型且连续的已初始化单元补全尾部。调用者保留未转移部分。嵌套值可以提供子对象和前缀作为候选。例子中，两个外部调用写入四个整数里的第一个和第三个，其余位置由调用者写入。[测试](../tests/test_call_subregions.py)核对四个实际地址、返回指针和终态值。重复写入同一位置会留下空洞，越过区间的写入缺少权限，二者都不能通过。
- **把重复的观察当作候选。** 例如 `len(x) = n` 和 `len(y) = n`，空间匹配只确定了 `x`。若纯条件只剩一个未绑定量，存在唯一的同类型已知值能让一个条件与另一个相同，就尝试 `y = x`。不同序列可能等长，原始 Require 替换后的全部条件都要证明。调用 VC 带有证明根，未核实前冻结依赖这次调用的结论。若它同时约束调用效果，只检查一次。[负控](../tests/test_result_projections.py)刻意让候选等长但首元素错误，后续返回值无论对错，两路均保留 UNKNOWN。
- **数学函数没有存储位置时，直接从入口确定关系。** 对 `safeExec P m X`，若 `P` 恰好允许一个状态 `s₀`，最小后置关系是 `X(a,t) = m(s₀,a,t)`。所需量必须已经由输入或读取得到。若出口使用续延，可以尝试恒等续延。保留原始 Require 和 Ensure，用户给出的逻辑值优先。[Rocq 证明](../paper/theory/ExactImages.v)刻画了何时这一组测试覆盖所有允许的关系绑定。检查性质必须对关系包含向上封闭。续延只能通过其对中间结果的要求参与检查。超出条件时只有选中绑定上的结论。空关系也能满足入口安全性。
- **有限归纳关系交给内核检查。** 归纳构造子暴露一个尚未覆盖的闭合状态对时，扩大候选集合，最多十二对。丢弃探测步骤后，重新归纳证明构造子闭包和每个成员上的所需性质。[测试](../tests/test_finite_cover.py)覆盖循环、错误性质和无限增长的状态空间。

### 怎样理解一个无法进入的示例

[独立复核](../paper/evidence/witnesses-rejections.json)对两路生成相同 Require 实例且均未能进入的 FormalEval 输入尝试反证。它只针对已推导的那组绑定，不改变原始执行结果。

- `p067_fruit_distribution` 的 4 个示例使用 ` apples && `，而 `fruit_apples_and` 的字符编码对应 ` apples and `。
- `p116_sort_array` 有一个示例含负数。题面要求非负，Require 的 `sort_array_116_int_range` 也要求每个元素非负。这个示例与两个条件冲突。

这两处是对输入与规约的检查结果。证明某个绑定不成立，不能排除另一个合法绑定，也不足以判定实现有错。三份证据可以分开核对，即 [C 驱动](../paper/evidence/witnesses-c-main.csv)、[新增的具体退出](../paper/evidence/witnesses-entries.json) 和[调用绑定的原始 VC](../paper/evidence/witnesses-bindings.json)。

## 与 Fulminate 对照

复用原版 Fulminate 的归档执行、负控和补充配置。本轮跑的是 TeSpec 一侧，按入口重新配对。[逐项结果](../benchmark/comparison/witnesses/formaleval.csv)把构建、链接、异常终止和规约判定分开。同代码比较核对函数签名、去掉注解等后的函数体及本地辅助函数，不保证两边规约等价。

| FormalEval | 原版 Fulminate 判定 | 补充配置判定 | 上轮 TeSpec 判定 | 本轮首轮判定 | 本轮含展开重跑 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 两边均有规约 273 | 80 | 150 | 257 | 262 | 264 |
| C 代码相同 209 | 47 | 111 | 195 | 200 | 201 |

在同代码的 209 个输入上，原版 Fulminate 的 160 个输入未能构建，另 2 个异常结束。共同判定的 46 个输入结果一致。TeSpec 另判定 154 个，Fulminate 独立判定 1 个，双方都未判定 8 个。把展开上限提高后，TeSpec 覆盖原版全部 47 个判定且结果一致，也覆盖补充配置全部 111 个判定。后者仍有 4 个泄漏诊断与 TeSpec 不同，[上轮复核](observers.md#与-fulminate-对照)定位到生成代码没有注销离开作用域的局部变量。

**可测范围与检查速度要分开。** [链接证据](../benchmark/comparison/witnesses/links.csv)显示，原版缺分配辅助函数的 25 个输入和补充配置缺排序例程且在 QCP 路径上匹配的 16 个输入，TeSpec 均通过两路检查。前者直接按声明构造分配后的资源，后者可用数学关系验证候选序列。对原版能够启动的 49 个同代码输入，Fulminate 各阶段合计用时 28.5 秒，TeSpec 对应 20 个作业合计 254.2 秒，上轮为 352.3 秒。这里各工具做的检查不同，TeSpec 的优势在缺少被调函数实现时仍能给出结论。

[另外 45 组 CN–QCP 配对](../benchmark/comparison/witnesses/legacy.csv)中，44 组有合格输入。1,505 对对应 1,493 个独立 QCP 调用。TeSpec 结果逐项与上一轮一致，1,086 次通过、390 次失败、29 次安全诊断。移植注解后的 CN 得到 1,093 次通过和 412 次失败。1,476 次共同规约判定完全一致。其余 29 次在移植版 CN 中对应 7 个通过和 22 个失败。按规约判定覆盖率，TeSpec 在这一组仍有缺口。无法据此宣称各组的逻辑 UNKNOWN 都严格更低。

## 复核与重跑

在仓库根目录运行以下命令。前两项从发布的证据重算实验统计及论文两张主表。最后一项重新检查形式化证明和 PDF。

```sh
python3 paper/scripts/audit-observations.py --series witnesses
python3 paper/scripts/check-call-tables.py
bash paper/build-popl.sh
```

从 C 重新生成原始报告时，[输入清单和实验环境](streams.md#复核与重跑)与[上一轮](observers.md#复核与重跑)相同。`$OLD` 是上一轮的原始报告目录。`$NEW`、`$DATA` 和 `$ALL` 使用新目录。`$CN` 保存 Fulminate 原始执行及负控，`$FORMAL_EVAL` 为题库根目录。历史 CSV 无法代替证明脚本或原始 VC。

```sh
set -eu
b=tools/benchmark
ev="$DATA/paper/evidence"
tables="$DATA/benchmark/comparison/witnesses"
mkdir -p "$ev" "$tables"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series witnesses --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series witnesses "$OLD" "$NEW" "$DATA"
done
python3 - "$ev/witnesses-reverse.csv" "$QCP" "$FE" "$DATA" <<'PYDATA'
import json, sys
from pathlib import Path
from tools.benchmark.automation import timeout_targets
ledger, qcp, fe, out = map(Path, sys.argv[1:])
targets = {k[:2] for k in timeout_targets(ledger)}
for suite, manifest, field in (("qcp", qcp, "id"), ("fe", fe, "task")):
    rows = [r for r in json.loads(manifest.read_bytes()) if (suite, str(r[field])) in targets]
    (out / (suite + "-repeat.json")).write_text(json.dumps(rows))
PYDATA
if [ "$(cat "$DATA/qcp-repeat.json" "$DATA/fe-repeat.json")" != '[][]' ]; then
  python3 "$b/main_study.py" "$DATA/repeat" --qcp "$DATA/qcp-repeat.json" \
    --fe "$DATA/fe-repeat.json" --without-hints --callback-fallback \
    --workers 1 --binary "$EXE" --runtime "$RUNTIME"
  python3 "$b/automation.py" "$NEW" "$DATA" --series witnesses --repeat "$DATA/repeat"
else
  python3 "$b/automation.py" "$NEW" "$DATA" --series witnesses
fi
python3 "$b/paired_admissions.py" "$NEW" "$ev/witnesses-admissions.json"
python3 "$b/binding_evidence.py" "$NEW" "$DATA"
python3 "$b/definition_reuse.py" "$NEW" "$ev/witnesses-definitions.json"
python3 "$b/ground_rejections.py" "$NEW" "$ev/witnesses-rejections.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/witnesses-callbacks.json"
for trial in scheduled depth; do
  flag=
  if [ "$trial" = scheduled ]; then flag=--fit-timeout; fi
  python3 "$b/depth_study.py" "$DATA/$trial" --retry-from "$NEW" --qcp "$QCP" \
    --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" $flag
  cp "$DATA/$trial/depth.json" "$ev/witnesses-$trial.json"
done
python3 "$b/driver_panel.py" --data "$DATA" --series witnesses
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series witnesses --data "$DATA"
```
