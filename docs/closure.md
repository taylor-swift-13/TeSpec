# 用具体执行实例化两路 QCP 验证条件

[765 个 C 入口](../paper/evidence/closure-c-main.csv) · [QCP 398 条规约](../regression/qcp-398/closure.csv) · [FormalEval 147 题](../benchmark/formaleval/closure.csv) · [上一轮](branches.md) · [论文](../paper/popl.pdf)

**首轮 Auto 联合判定 663/765（86.67%），上轮为 660/765（86.27%）。** 其中 7 个 FAIL。首轮后按预算选择循环重跑，可判定 669/765（87.45%）。最初因外部声明而停下的 169 个输入全部完成 inline 执行并通过两路检查。

## 判定和执行

每行三元组依次为 PASS、FAIL、UNKNOWN。联合检查按输入计一次。一个输入即使已经返回，仍可能有未证明的客户端 VC。外部调用子集包含在 FormalEval 内。所有判定取自交互式证明前的 Auto 结果。

| 输入 | 完整退出 | inline | modular | 联合 | 上轮联合 UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: |
| QCP 398 | 373 | 347 / 6 / 45 | 331 / 5 / 62 | 324 / 7 / 67 | 70 |
| FormalEval 367 | 333 | 332 / 0 / 35 | 332 / 0 / 35 | 332 / 0 / 35 | 35 |
| 合计 765 | 706 | 679 / 6 / 80 | 663 / 5 / 97 | 656 / 7 / 102 | 105 |
| 外部调用 169 | 169 | 169 / 0 / 0 | 169 / 0 / 0 | 169 / 0 / 0 | 0 |

- 由 UNKNOWN 转为 PASS 的编号为 239、240、577、588。由 PASS 转为 UNKNOWN 的编号为 590。两轮共同完成的 706 次执行，返回值和终态内存摘要逐项相同。
- 71 道题里的 435 次外部调用，322 次局部完成，43 次借回未改动的资源，3 次单独证明前件，45 次单独证明后件，16 次需要资源借用与后件证明，6 次同时证明前后件。
- [原始查询对照](../paper/evidence/closure-vcs.csv)覆盖上轮全部 510 条未决查询。8 条相同查询取得证明，245 条仍未决，257 条身份改变。变化项不作为已证明项。[反向记录](../paper/evidence/closure-reverse.csv)保留本轮每条未决查询的来源。
- 回收未使用的时间后，[新增的内核证明](../paper/evidence/closure-automation.json)涉及 17 条 VC、8 个分支、7 个输入。其中 5 个输入最终通过两路检查。这里统计实际用到回收时间的证明，不能把所有这些输入都算成相对上轮的新增通过。

[配对计时](../paper/evidence/closure.json)沿用 761 个普通 C 驱动和 4 个历史数值回调。正式判定表用[单独执行的 4 个回调 main](../paper/evidence/closure-callbacks.json)替换后四项。回调均到达调用点，3 个缺函数指针规约，1 个缺逻辑解释，均保留为 UNKNOWN。主实验不计单独的回调重跑、消融、循环加深、串行重放和 CN 对照用时。

第 239、240 条需要保留全局标量的当前值。第 577、588 条涉及调用者保留的资源和归纳关系。第 590 条通过了 inline，modular 还有 4 条原始 VC 未决。第 820 条也有 1 条此前已证明的 VC 重新未决，该输入另有未解决的目标。

按相同预算串行重跑这两个作业，第 820 条的这条 VC 恢复通过，第 590 条的 4 条仍未决。另做[旧证明脚本重放](../paper/evidence/closure-replay.json)，核对目标与上下文后，在每批 60 秒的上限内分别用 22.93 秒和 17.59 秒重新检查第 590、820 条的旧证明。这 5 条 VC 均得到证明。两次复查均不计入首轮结果。

## 效率和复用

| 三个工作进程 | 上轮 | 本轮 |
| --- | ---: | ---: |
| 首轮联合判定率 | 86.27% | 86.67% |
| 墙钟秒数 | 1,963.65 | 2,046.31 |
| CPU 秒数，含子进程 | 6,259.25 | 6,508.80 |
| 每个判定的 CPU 秒数，计入未决成本 | 9.48 | 9.82 |

本轮相对上轮的墙钟变化为 +4.21%，CPU 变化为 +3.99%。用时包含未决输入。机器同时运行了其他实验，单次测量只能说明本次运行成本。

[入口凭证](../paper/evidence/closure-admissions.json)显示 398 次编译服务了 796 个成功的入口证明请求。两路在 397 个入口上都完成了内存读回复核。[同一组定义请求](../paper/evidence/closure-definitions.json)重放了 1,473 次加载。有缓存时解析 175 次，关闭缓存时解析 1,384 次，耗时中位数从 1.27 秒变为 1.12 秒。解析输出和拒绝记录保持一致。解析本身只占总时间的一小部分，重复编译和未完成的证明搜索更值得关注。

## 从 C 入口到调用点

C `main` 负责初始化对象并调用目标函数。工具在调用点捕获实参、对象范围、地址关系和已初始化的内容。随后用 QCP 检查目标函数。inline 展开可用的函数体并观察逐轮不变式，modular 使用调用规约并检查断言和归纳义务。若调用只有声明，inline 需要给出一个合法的返回值和终态，modular 仍须覆盖规约允许的选择。举例来说，当一个接口的所有合法地址都非空时，可以提前通过一个独立 VC 固定分支方向，后面仍要保留不同地址携带的资源。算法与负控见[调用关系实验](branches.md#从调用关系里提取分支条件)。

### 哪些值应当固定

调用者和被调函数都可以有名为 `k` 的逻辑参数。若调用者的 `k` 是 5，相继调用两次自增函数，两个被调函数实例中的 `k` 可以分别为 5 和 6。按名字全局替换会污染第二次调用。当前做法按声明和作用域识别逻辑槽位，把已经确认的输入代回调用者留下的资源，再与被调函数的目标合并，保留尚待求解的局部存在变量。实际返回值参与后件检查，进入匹配器的字段路径保持完整，数值地址在算术查询时化简。

同样的区分适用于全局变量。入口记录了 `counter` 的地址和初值 7，执行自增后，下一个断言必须读到 8。未提及该标量的断言可以保留它当前的存储单元。显式提到该单元时仍要检查值和类型。对于指针，这一步只保留指针槽。[正反测试](../tests/test_entry_and_annotation_scope.py)检查了当前值、过期值以及嵌套作用域。[Rocq 证明](../paper/theory/ObservationFrames.v)从已解析的类型化槽位开始，给出了替换等价性和只代入一侧时的反例。

函数值还有一个容易遗漏的条件。若 `c` 的类型是 `A → S → A → S → Prop`，在等式 `c = f` 里，左边会帮助 Rocq 推断右边匿名函数的参数类型。代入之后两边都是 `f`，就可能没有任何类型线索。生成器从已解析的值域和状态类型给恒等延续的参数显式标注类型。这样即使两边都已展开，Rocq 也能独立检查等式。[回归测试](../tests/test_exact_entry_image.py)直接编译这一类没有期望类型的等式。调用者显式提供的函数值保持原样。

### 如何处理未定的逻辑值

[定义索引](../spectest/auto_imported_facts.py)沿已冻结的导入和重导出关系识别可见的归纳命题。若构造子引入一个未知整数，已知前提形如 `a ≤ x` 或 `x ≤ b`，搜索可以试用已知端点。后面的所有前提必须用同一个见证成立。当前搜索深度上限为 5。局部选择无解只表示本次搜索未完成。证明仍须通过原始目标和依赖检查。

### 怎样保留已完成的工作

[证明调度](../spectest/auto_decide.py)按检查方式和 VC 种类共享截止时间。每组默认 20 秒，按照整秒分配证明搜索，初始分批阈值为 16 个不同的证明根。遇到多个根共同支持一个 VC 时保持完整。每一批编译结束并检查依赖后，才保留其中通过的目标。进程超时前输出的文本不能充当证明。新批次沿用原截止时间。

[隔离实验](../paper/evidence/closure-checkpoints.json)从上轮逐项记录里选出全部 18 个含多条超时 VC 的批次，共 322 条，固定旧目标、证明策略和每组 20 秒预算。使用单个工作进程，关闭编译对象缓存，按关、开、开、关的顺序切换分批和单根限时。关闭时两轮都没有可用证明。开启时两轮分别验证了 16、15 条，其中 15 条在两轮都成功，分布在 7 批中。两轮的累计时间均值从 360.55 秒降至 330.50 秒。超时的批次从 36/36 降至 20/36。没有一个批次全部证明，超时中断的批次也未贡献证明。

仅仅平均分配时间会让少数困难目标提前停止。最终调度在各组首轮结束后统计实际剩余时间。若只剩一组未决，该组已经证明部分目标，且余下的目标都有完整的开放记录，就集中剩余时间再检查它们一次。额外分配上限为一组的时间，整个分支仍然最多按组数乘以 20 秒分配证明搜索。机器检查记录的 `recovered_with_slack_ms` 是这次分配的上限。

每条未决 VC 都记录它所属的输入、执行方式、原始目标、绑定和环境。只有这些身份一致时才比较前后证明结果。若上轮有内核证明的查询重新变为未决，就按整个作业串行重放。单独重放和加深循环的结果均不改写首轮判定。

## 为什么有些入口找不到见证

[按入口反证](../paper/evidence/closure-rejections.json)和[资源公理诊断](../paper/evidence/literal-audit.json)回答不同问题。

- 4 个示例用 `&&` 表示合取，规约要求的是单词 `and`。另一个示例提供了负数，前件要求非负数。这 5 次反证只排除给定绑定。
- 另外 4 道题的 8 个输入要求 `GlobalStrings LitMap`。导入库的 `GlobalStrings_split` 可以对任意字符串拆出一份存储。这份存储要求字符串载荷中每个字节严格大于零。将规则实例化为仅含一个零字节的字符串就产生矛盾。选择来自拆分规则的量化域，与驱动实际用到的字符串无关。
- Rocq 在每个原始入口上证明了第二组条件结论。相应拆分公理在 Auto 允许的假设之外，证据单列。前后两轮的 C 驱动、捕获、绑定、生成源码、上下文和目标逐项核对。这两组都没有计为被测函数的 PASS 或 FAIL。

[资源容量定理](../paper/theory/ResourceDomain.v)给出了更一般的检查方法。如果每个尚未借出的键都可以拆出一份资源，对任意有限组互异的可选键，堆中必须同时容得下它们的互不重叠见证。一个键的局部要求无解，就能排除整个前件。若每个键的资源至少占一定数量的单元，这些下界的和就不能超过原始堆的大小。定理把拆分规则写作前提。对具体库的诊断由[独立脚本](../tools/benchmark/literal_audit.py)执行，不参与通用求值和 VC 搜索。

## 未决原因与下一步

[按输入划分](../paper/evidence/closure-automation.json)，仅 inline 未决 7 个，仅 modular 未决 22 个，两路都未决 73 个。只剩原始 VC 的输入还有 30 个，共 407 条未决 VC。其中 220 条已完成编译但有开放的根，101 条在轮到它们之前已耗尽组预算，32 条在执行中超时。应优先用可核对的共同前提拆分长证明，按预计能完成的整条输入调度。对缺失权限、入口不可满足和完成证明后仍无法执行的输入，要分别处理。

[统一加深](../paper/evidence/closure-depth.json)将 12 个循环受限输入的轮数上限从 64 提到 2,048。[自动选择](../paper/evidence/closure-scheduled.json)按首次受限执行耗时乘以 32 估算费用，要求仍在 30 秒预算内，且另一侧已通过或也符合条件。本轮选出 6 个，增加 6 个联合通过。各作业用时之和分别是 540.46 和 58.05 秒。FormalEval 全部示例都可判定的题数从 129 道增至 133 道。逐条表中 `paired` 和 `paired_after_schedule` 可分别复核这两种口径。

## 与 Fulminate 对照

[FormalEval 配对](../benchmark/comparison/closure/formaleval.csv)复用原生 Fulminate 实验、矛盾后件负控和补充配置的归档记录。本轮重新运行 TeSpec。相同代码指移除注解、空白与预处理指令后，目标签名、函数体和局部辅助定义的 C 记号相同。注解、头文件和整数语义仍可能不同。

| FormalEval | 输入 | 原生 Fulminate 判定 | 补充配置判定 | TeSpec 首轮 | TeSpec 自动加深后 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 有两种规约 | 273 | 80 | 150 | 262 | 264 |
| 同代码 | 209 | 47 | 111 | 200 | 201 |

同代码输入中，原生 Fulminate 有 160 次在构建阶段停止，2 次异常退出。其余 47 次均给出判定。双方 46 次首轮结论相同，余下 1 次执行需要 1,101 轮，自动加深后也一致。原生能启动的 49 次调用上，Fulminate 各阶段合计 28.5 秒，TeSpec 对应的 20 个作业合计 252.2 秒，包含两路执行与证明搜索。两者成本差距明显。这里衡量从给定源码到得出判定的覆盖率，不能把构建失败当作逻辑 UNKNOWN。

[链接记录](../benchmark/comparison/closure/links.csv)显示，原生同代码的 25 个链接失败只涉及分配辅助函数。补充配置中，16 次调用的链接日志点名了 QCP 执行路径上的排序操作。TeSpec 通过声明描述的返回关系和所有权检验这 16 次调用，均通过两路检查。这里的能力是检验缺失实现时允许的调用效果。它不能说明另一种规约语言无法表达排序。

### CN–QCP 的 45 组对照

[逐条配对](../benchmark/comparison/closure/legacy.csv)覆盖 45 组中的 44 组，另外一组没有满足配对条件的输入。1,505 对共用 1,493 次不同的 QCP 调用。所有配对和上轮的结论逐项一致。两进程的 QCP 实测墙钟时间从 1,249.84 秒变为 1,289.68 秒，增幅 3.19%。差异很小，两次测量都有其他任务同时运行。

TeSpec 给出 1,086 个 PASS、390 个 FAIL 和 29 个安全诊断。移植到在用 CN 版本的注解得到 1,093 个 PASS、412 个 FAIL。双方都有规约判定的 1,476 对全部一致。另 29 对中，移植版 CN 有 7 个 PASS、22 个 FAIL。

[安全复查](../benchmark/comparison/closure/legacy.json)使用去掉插桩的 27 个不同驱动。UBSan 复现了 9 次有符号溢出、1 次空指针读取。Clang 标出了 1 个驱动里的未初始化读取，该驱动用于 3 对。其余 16 对中，地址在 C 执行里有效，但调用者没有交出相应的读写权限。原生 CN 对这 16 对均报告访问失败。上述检查与后件判定分列。

## 复核与重跑

在仓库根目录运行以下命令。前两项从发布的证据重算实验统计及论文两张主表。最后一项重新检查形式化证明和 PDF。

```sh
python3 paper/scripts/audit-observations.py --series closure
python3 paper/scripts/check-call-tables.py
bash paper/build-popl.sh
```

从 C 重新生成原始报告时，[输入清单和实验环境](streams.md#复核与重跑)与[上一轮](branches.md#复核与重跑)相同。`$OLD` 是上一轮的原始报告目录，`$OLD.log` 为当时的计时日志。`$NEW`、`$DATA` 和 `$ALL` 使用新目录。`$CN` 保存 Fulminate 原始执行及负控，`$FORMAL_EVAL` 为题库根目录。复核会编译原先保存的 Rocq 脚本，请使用可信的本地原始报告。历史 CSV 无法代替证明脚本或原始 VC。

```sh
set -eu
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
b=tools/benchmark
ev="$DATA/paper/evidence"
tables="$DATA/benchmark/comparison/closure"
mkdir -p "$ev" "$tables"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series closure --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series closure "$OLD" "$NEW" "$DATA"
done
python3 - "$ev/closure-reverse.csv" "$QCP" "$FE" "$DATA" <<'PYDATA'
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
  python3 "$b/automation.py" "$NEW" "$DATA" --series closure --repeat "$DATA/repeat"
else
  python3 "$b/automation.py" "$NEW" "$DATA" --series closure
fi
python3 "$b/paired_admissions.py" "$NEW" "$ev/closure-admissions.json"
python3 "$b/binding_evidence.py" "$NEW" "$DATA" --series closure
python3 "$b/checkpoint_study.py" "$OLD" "$ev/closure-checkpoints.json" \
  --ledger paper/evidence/branches-reverse.csv
python3 "$b/receipt_replay.py" "$OLD" "$NEW" "$ev/closure-reverse.csv" "$ev/closure-replay.json"
python3 "$b/literal_audit.py" "$OLD" "$ev/literal-audit.json"
python3 "$b/definition_reuse.py" "$NEW" "$ev/closure-definitions.json"
python3 "$b/ground_rejections.py" "$NEW" "$ev/closure-rejections.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/closure-callbacks.json"
for trial in scheduled depth; do
  flag=
  if [ "$trial" = scheduled ]; then flag=--fit-timeout; fi
  python3 "$b/depth_study.py" "$DATA/$trial" --retry-from "$NEW" --qcp "$QCP" \
    --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" $flag
  cp "$DATA/$trial/depth.json" "$ev/closure-$trial.json"
done
python3 "$b/driver_panel.py" --data "$DATA" --series closure
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series closure --data "$DATA"
```
