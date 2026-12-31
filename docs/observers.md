# 用具体调用检验 QCP 规约

[765 个 C main 的结果](../paper/evidence/observers-c-main.csv) · [398 条 QCP 规约](../regression/qcp-398/observers.csv) · [FormalEval 147 题](../benchmark/formaleval/observers.csv) · [上轮结果](streams.md) · [论文](../paper/popl.pdf)

**过去因外部调用中止的 169 个输入全部通过了 inline 和 modular。** 上轮有 156 个通过。新增的 13 个判定都沿用已有的返回值和终态，不需要增加手写模型。这组覆盖 71 道题的部分输入，包含 435 次外部调用。322 次在本地完成，43 次借用后归还未变的资源，3 次需要单独的入口证明，45 次需要后件守卫，16 次既借用资源又需证明后件，6 次需要分别证明前件与后件。

## 自动判定率

从 C `main` 执行到目标调用，捕获实参和内存。两个模式从同一入口生成 QCP 义务。inline 展开有函数体的调用，逐次检查实际到达的循环头。modular 按被调函数规约继续，检查普通断言和循环归纳义务。联合通过需要两路都通过且 inline 确认返回值和终态。单路有依据的反例可以确定联合失败。实验保留原输入给定的 6 个外部函数体，移除归档逻辑值和类型提示，只统计 Auto，不启用 ITP。

下表的三元组依次为通过、失败、未决。每个输入只计一次。外部调用一行包含在 FormalEval 中。

| C 入口 | 完整退出 | inline | modular | 联合 | 上轮联合未决 |
| --- | ---: | ---: | ---: | ---: | ---: |
| QCP 398 | 361 | 336 / 6 / 56 | 321 / 5 / 72 | 310 / 7 / 81 | 82 |
| FormalEval 367 | 328 | 328 / 0 / 39 | 325 / 0 / 42 | 325 / 0 / 42 | 61 |
| 合计 765 | 689 | 664 / 6 / 95 | 646 / 5 / 114 | 635 / 7 / 123 | 143 |
| 外部调用 169 | 169 | 169 / 0 / 0 | 169 / 0 / 0 | 169 / 0 / 0 | 13 |

[固定口径的版本对照](../paper/evidence/observers.json)采用 761 个普通驱动和 4 个历史数值回调，其中一侧 modular 未启动。上表改用[单独重跑的 4 个真实回调驱动](../paper/evidence/observers-callbacks.json)。4 个都到达目标调用，其中 3 个缺回调行为证明，1 个缺数学解释。联合结果不变。

- 判定率从 622/765（81.31%）升至 642/765（83.92%）。首轮的 615 个通过和 7 个失败全部保留。共同完成的 683 个输入，返回值和终态摘要全部相同。FormalEval 全部示例都能判定的题目从 113 道增至 125 道。
- [新增的 6 个具体退出](../paper/evidence/observers-entries.json)均获双路通过。5 个恢复了新的入口见证，其中两个将声明范围之外的终止零留给调用者。另外 1 个用原入口证明完成了执行。其他 14 个新增通过原来都已有退出，7 个只差 modular，1 个只差 inline，6 个两边都缺。
- 原先 573 个未决查询中，[52 个相同查询](../paper/evidence/observers-vcs.csv)获得内核证明，66 个在对应位置不再产生，455 个仍未决。[反向对照](../paper/evidence/observers-reverse.csv)确认本轮没有新增未决查询。52 条证明分布在 19 个输入中，其中 9 个输入获得新的联合判定。消失的 66 个查询没有计为已证明。
- 主实验采用 3 个工作进程，本轮墙钟 2,278.89 秒。含子进程的 CPU 总时间从 9,609.01 秒降至 7,044.30 秒，摊到每个判定从 15.4 秒降至 11.0 秒，已计入未决输入的开销。上轮主机有休眠，且实验并发负载不同。对比[上轮独立复跑](../paper/evidence/streams-repeat.json)的 7,753.75 CPU 秒，本轮下降 9.1%。该复跑共判定 625 个，与本轮比较有 18 个新增、1 个因 modular 超时退回未决。主表只对比预先选定的两轮。
- [共同入口审计](../paper/evidence/observers-admissions.json)把 761 个普通驱动中保留的 770 份成功凭证核对为 385 次编译、385 次复用。其中 383 对两路都完成了入口回读。另有 2 对缺执行确认，不能把前件证明直接当作完成执行。这里仅统计有成功凭证的请求。审计核对了两路完整请求摘要，并独立重算保留下来的 VC、脚本、布局和依赖信息。临时对象以及当时的环境不在发布表内。

## 剩余 123 个 UNKNOWN 怎么办

[逐路诊断](../paper/evidence/observers-automation.json)按同一输入汇合原因。28 个只差 modular，11 个只差 inline，84 个两侧都有阻碍。47 个已有具体退出。优化的目标是减少未决的输入和未完成的题目，单个程序生成的 VC 数量只说明工作量。

**QCP 的 81 条未决**中，33 条只剩证明，共 409 个未决查询。12 条只剩堆蕴含，16 条同时涉及堆蕴含和返回，4 条涉及堆蕴含和其他义务，1 条只剩返回。仅 2 条只缺一条 VC。下一步优先让同一组存在见证同时约束堆、返回和框架，对每种可行资源拆分保留约束。其余 48 条还受候选入口、注释绑定、访问权限、回调或类型限制影响。

**FormalEval 的 42 个未决**中，17 个停在入口证明（14 次拒绝，3 次超时），12 个达到循环上限，8 个需要调用权限，2 个入口证明后执行超时，2 个没有接受候选，1 个两路执行不完整。证明拒绝只针对本次候选。应先检查同一个 C 初态是否有另一组合法绑定，再区分输入本身违反前件和求解器缺少证据。

### 额外预算能解决多少

对[全部 12 个达到循环上限的输入](../paper/evidence/observers-depth.json)，把两路上限从 64 统一提高到 2,048，其他限制不变。6 个作业耗时合计 520.67 秒。6 个输入通过，4 个转为超时，另外 2 个在 inline 释放局部数组时无法撤销内存权限，modular 仍有返回义务。按“首次运行后只加深受限输入”的策略，联合判定为 648/765，未决 117 个，FormalEval 全部输入都能判定的题目增至 129/147。

另对 2 个在入口证明后 modular 执行超时的输入，以单个工作进程重跑其所在的整个作业，保留全部 3 个 C 驱动，核对入口、预算和终态摘要。原有 1 个通过不变，超时的 2 个中有 1 个恢复通过，另 1 个仍超时。这次复跑和循环加深均不计入主表。

## 哪些信息可以自动推导

假设 C 客户端逐次询问当前前缀里有没有某个整数。规约允许命中时返回任意非零整数，未命中时只能返回零。自动化只需确定这次调用能走哪个分支。一旦把所有非零值都改成 1，后面的客户端若检查 `r == 2` 就可能漏掉反例。

这给出三种处理方式，适用于同一个 QCP 调用点。

1. **保留符号值。** 无法排除分支，也不能唯一确定结果时，保留原后件和全部候选。inline 若需要读取某个具体值，可以另找一个满足整个调用关系的见证。这个见证不能代替 modular 中的所有可能结果。
2. **排除不可能的分支。** 用已绑定的只读实参和当前后继中的闭合值询问数学定义。比如前缀是 `[5,3,2,9,0]`，待查整数是 `123`。排除命中需要证明 `123` 不在该前缀中。排除另一次调用的未命中则要证明该元素确实出现。整数和布尔比较同样保留原比较式的否定。每次使用都有独立的原始 VC。
3. **替换唯一确定的坐标。** 对 `r = f(a)` 证明 `f(a) = b`。对包含整数返回位置的关系 `G`，证明 `G(b)` 与 `∀y, G(y) → y = b`。即使两条证明都成功，也必须保留其他约束、所有权和调用者的帧。单个原子有解不能证明整个后件有解。

批量计算使用观测值和短计数循环，最多请求 128 个项。按需查询只在有多个后继时尝试闭合谓词，最多 512 次，参数为整数或不超过 128 项的整数序列。查询器不能发出判定。计算失败或预算耗尽会保留原式。错误提案即使让下游出现 `INVALID`，只要必要前提未核验，就不能作为反例。见[执行报告字段](usage-reference.md)和[原始 VC 与负控](../paper/evidence/observers-projections.json)。

同一入口的逻辑变量可以有多种合法取值。找路径只需覆盖各组允许结果的并集。要保证某个性质，先选定一组绑定，再对它允许的所有结果验证该性质。把一次允许返回 0 或 1 的调用拆成两次各自只允许一个值的调用，会凭空增加“保证返回 0”的能力。[Rocq 证明](../paper/theory/MatchFamilies.v)给出了这两种查询的精确转移条件。[多次调用的组合定理](../paper/theory/AdaptiveCalls.v)允许后一次询问依赖前一次回答。证明针对已经解析的逻辑关系，C 语义、命题生成和符号解析由 QCP 提供。

### 单独开关优化

[上轮已证明入口后发生超时的 5 个外部调用输入](../paper/evidence/observers-ablation.json)各跑两次 modular。同一执行器和原有预算，每次使用新进程，交替执行顺序。关闭标量、关系和按需谓词投影时，5 次全超时。开启后 5 次全部通过。377 条原始 VC 中，77 条需要进一步证明，全部由内核检查，其中包括 38 个分支排除、24 个整数等式和 5 个关系见证与唯一性条件。合计墙钟时间从 176.77 秒降到 85.20 秒。这里的“外部调用输入”按历史阻塞点预选，实际节省也来自对有函数体的内部调用做模块化检查。

[入口证明共享](../paper/evidence/observers-entry-cost.json)固定已有依赖复用，在同一组 5 次调用上按关、开、开、关各启动独立进程，Rocq 每组限时 60 秒。共享使每轮入口编译从 10 次降到 5 次，全部目标编译从 33 次降到 28 次，辅助编译保持 6 次。补回由同一证明服务的请求后，编译脚本及返回码逐项计数相同。C 入口、inline 返回与终态、两路 VC 判定均一致。墙钟中位数从 60.69 秒降到 60.41 秒，CPU 中位数从 64.47 秒降到 57.07 秒。这个实验中入口编译工作减半，双路并行时用户等待时间几乎没变。两项局部实验的加速比例仅适用于各自的样本。

[定义加载对照](../paper/evidence/observers-definitions.json)重放同一批 1,440 次请求。使用 32 项缓存后，解析次数从 1,330 降至 171，875 次成功和 565 次拒绝的上下文摘要与关闭缓存时一致。墙钟中位数从 1.68 秒降至 1.31 秒。下一步削减成本应优先减少重复证明和分支搜索，进一步优化解析对总时间的影响很小。

## 与 Fulminate 对照

复用归档的 Fulminate 原生运行和负控，重新执行 TeSpec 一侧。[配对表](../benchmark/comparison/observers/formaleval.csv)区分构建、链接、异常退出和规约判定。相同 C 代码按去掉注解、预处理指令及空白后的签名、函数体和本地辅助函数匹配。它不能保证两种语言中的规约等价。

| FormalEval 固定预算 | Fulminate 原版判定 | 补充配置判定 | 上轮 TeSpec 判定 | 本轮 TeSpec 判定 | 本轮未决 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 两边均有规约 273 | 80 | 150 | 249 | 257 | 16 |
| C 代码相同 209 | 47 | 111 | 189 | 195 | 14 |

同代码的 209 个输入中，原版 Fulminate 有 160 次构建失败，2 次异常退出。双方共同判定 46 次且结果一致，TeSpec 单独判定 149 次，Fulminate 单独判定 1 次，双方都未判定 13 次。[原始链接记录](../benchmark/comparison/observers/links.csv)中有 11 道题的 25 次调用因缺少实现而链接失败，涉及 3 个分配辅助函数，均出现在 QCP 的外部调用路径上。TeSpec 在 25 个输入中均用数学规约构造效果并通过双路检查。

补充配置下，缺失排序操作且 QCP 路径也调用该操作的同代码输入有 13 个，12 个通过双路检查。这里可以用数学关系约束结果次序和排列，同时保留调用者对其余内存的所有权。

原版独自完成的那次调用需要 1,101 次循环。统一加深后，TeSpec 在同代码集合判定 196/209，覆盖原版给出判定的全部 47 个和补充配置给出判定的全部 111 个。在 273 个配对输入上相应为 259/273，覆盖原版的 80 个和补充配置的 150 个。覆盖表示双方都给出结果，仍需逐项比较结论。

原版 Fulminate 启动成功的同代码 49 个输入，原生各阶段总计 28.5 秒（执行 16.4 秒）。对应的 20 个 TeSpec 作业总计 352.3 秒，包含两路检查和证明。补充配置中 4 个同代码输入出现资源泄漏报告与 QCP 通过的分歧，见[作用域对照](../benchmark/comparison/effects/README.md)。

[另一套 45 组 CN 配对](../benchmark/comparison/observers/legacy.csv)中 44 组有合格输入，1,505 对对应 1,493 个互异的 QCP 调用。本轮为 1,086 次通过、390 次失败、29 次安全诊断，逐项与上轮相同。8 次 inline 未决但 modular 已反证。双方联合未决都为零的比较对象是移植到当前 CN 检查器的版本。它给出 1,505 个契约判定，TeSpec 的 1,476 个契约判定全部与其一致。29 次安全诊断单列。原版 Fulminate 仅 372 次进入运行阶段。

因此，同代码任务上的优势体现在更多输入能走完检查，尤其是缺少实现的调用。构建失败不能算作逻辑 UNKNOWN。现有实验无法支持所有集合上的 UNKNOWN 都严格低于 Fulminate，也不能推断原生检查更慢。

## 复核与重跑

运行 `python3 paper/scripts/audit-observations.py --series observers` 从发布表重算统计。运行 `python3 paper/scripts/check-call-tables.py` 对照论文的两张主表。用 `bash paper/build-popl.sh` 检查论文引用的 Rocq 模块、编译后证明、全局假设和排版。

要从 C 重新生成数据，沿用[上轮的输入清单与环境](streams.md#复核与重跑)。`$OLD` 和 `$OLD_ALL` 指向上轮主实验及 CN 配对实验原始目录。`$NEW`、`$ALL`、`$DATA` 使用新目录。`$FROZEN` 按上轮的冻结步骤从当前执行器及运行时代码生成。历史结果表不足以重建原始 VC 和脚本。

```sh
b=tools/benchmark
ev="$DATA/paper/evidence"
mkdir -p "$ev"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series observers --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series observers "$OLD" "$NEW" "$DATA"
done
python3 "$b/automation.py" "$NEW" "$DATA" --series observers
python3 - "$ev/observers-automation.json" "$FE" "$DATA/timeout-jobs.json" <<'PYDATA'
import json, sys
from pathlib import Path
diagnostic, manifest, out = map(Path, sys.argv[1:])
jobs = {r["task"] for r in json.loads(diagnostic.read_text())["arms"]
        if r["suite"] == "fe" and r.get("timeout_after_proof")}
rows = [r for r in json.loads(manifest.read_text()) if r["task"] in jobs]
out.write_text(json.dumps(rows))
PYDATA
if [ "$(cat "$DATA/timeout-jobs.json")" != '[]' ]; then
  python3 "$b/main_study.py" "$DATA/serial" --fe "$DATA/timeout-jobs.json" \
    --without-hints --callback-fallback --workers 1 --binary "$EXE" --runtime "$RUNTIME"
  python3 "$b/automation.py" "$NEW" "$DATA" --series observers --entry-repeat "$DATA/serial"
fi
python3 "$b/paired_admissions.py" "$NEW" "$ev/observers-admissions.json"
python3 "$b/definition_reuse.py" "$NEW" "$ev/observers-definitions.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
python3 "$b/depth_study.py" "$DATA/depth" --qcp "$QCP" --fe "$FE" --binary "$EXE" \
  --runtime "$RUNTIME" --retry-from "$NEW"
python3 "$b/word_controls.py" "$NEW" "$DATA/words"
python3 "$b/projection_controls.py" "$NEW" "$DATA/projections" --all-kinds
for study in callbacks depth words projections; do
  cp "$DATA/$study/$study.json" "$ev/observers-$study.json"
done
python3 "$b/driver_panel.py" --data "$DATA" --series observers
python3 "$b/scalar_ablation.py" "$OLD" "$FROZEN" "$DATA/ablation" --baseline streams
cp "$DATA/ablation/scalars.json" "$ev/observers-ablation.json"
python3 "$b/effect_reuse.py" "$DATA/entry-cost.json" --proof-ms 60000 --paired-entry \
  --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" \
  --tasks fe/p090_next_smallest fe/p013_greatest_common_divisor
cp "$DATA/entry-cost.json" "$ev/observers-entry-cost.json"
```

加载 CN 实验环境，复用原始 Fulminate 的运行与负控记录，重新运行配对的 QCP 输入。

```sh
tables="$DATA/benchmark/comparison/observers"
mkdir -p "$tables"
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/owned_evidence.py" "$OLD_ALL" "$ALL" "$ev/observers-owned.json"
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series observers --data "$DATA"
python3 paper/scripts/check-call-tables.py --data "$DATA"
```
