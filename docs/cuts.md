# 从外部调用效果到双路自动判定

[全部 C 入口](../paper/evidence/cuts-c-main.csv) · [398 条 QCP](../regression/qcp-398/cuts.csv) · [147 题 FormalEval](../benchmark/formaleval/cuts.csv) · [实验汇总](../paper/evidence/cuts.json) · [论文](../paper/popl.pdf)

与[上一版](joint.md)在相同 C 输入和预算下比较，**首轮自动判定由 669 增至 671，未决由 91 降至 89**。按默认成本规则加深后，判定由 675 增至 677，未决由 85 降至 83。两版都排除了 5 个不满足前件的输入。全量首轮耗时增加 3.09%。

最初因外部调用无法具体化而中断的 169 个输入来自 71 道 FormalEval 题，两版都已全部双路通过。这 169 个输入中的 435 次调用按所需证明归类，322 次局部闭合，43 次借用不变资源，3 次需要入口证明，另 67 次需要后件守卫。在最后一组中，16 次还要借用资源，6 次还要做入口证明。

## 固定输入对比

表格按 `PASS / FAIL / INVALID / UNKNOWN` 排列。出口要求 inline 有返回结果、终态内存且外部调用效果已获确认。到达出口后，仍可能有客户端义务未闭合。

| 语料 | 版本 | 出口 | inline | modular | 联合首轮 | 联合加深后 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| QCP | 上版 | 373 | 350 / 6 / 0 / 42 | 334 / 5 / 0 / 59 | 329 / 7 / 0 / 62 | 329 / 7 / 0 / 62 |
| QCP | 本版 | 373 | 350 / 6 / 0 / 42 | 336 / 5 / 0 / 57 | 331 / 7 / 0 / 60 | 331 / 7 / 0 / 60 |
| FormalEval | 上版 | 334 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 339 / 0 / 5 / 23 |
| FormalEval | 本版 | 334 | 334 / 0 / 5 / 28 | 333 / 0 / 5 / 29 | 333 / 0 / 5 / 29 | 339 / 0 / 5 / 23 |
| 合计 | 上版 | 707 | 683 / 6 / 5 / 71 | 667 / 5 / 5 / 88 | 662 / 7 / 5 / 91 | 668 / 7 / 5 / 85 |
| 合计 | 本版 | 707 | 684 / 6 / 5 / 70 | 669 / 5 / 5 / 86 | 664 / 7 / 5 / 89 | 670 / 7 / 5 / 83 |

两版 765 个驱动的 C 源码、`main` 和入口摘要全部相同，707 个完整执行的返回值和终态内存也全部相同。首轮的 89 个未决输入中，36 个已经到达出口。65 个两路未决，19 个只剩 modular，5 个只剩 inline。FormalEval 所有示例均有实现判定的题两版都是首轮 130 道、加深后 134 道。若把已排除的输入也视为已分类，则分别有 132 和 136 道。

- QCP 118 和 736 的 inline 保持通过，modular 从未决变为通过。118 的递归资源现在能归约到基例。736 的边界检查保留原始断言，并核验余下的堆。另有 581 和 613 从边界失败推进到原始 VC，仍然未决。
- FormalEval 的 `p153` L19 两路都从未决变为通过。`p112` L13 的 inline 仍通过，modular 的 5 条旧目标在相同标识下重新未决。按预定规则将整个作业串行复跑，三个输入全部通过，[五条目标逐一恢复](../paper/evidence/cuts-automation.json)。这次复跑只用来识别波动，不改变首轮计数。

## 自动化应该优化什么

**优先解决卡住整次调用的最后一个条件。** 固定一个 C `main`，把实参、指针别名、对象边界和初始化字节捕获一次，两路从同一份入口开始。对完全相同的输入，发布表同时记录驱动、源码、入口和出口摘要，以及每路判定和未决原因。新增判定、丢失判定、总成本分别报告。一次测试中即使有一百条 VC 已获证明，只要两路还没有联合判定，它在分子中仍计零。

- 有函数体时，inline 实际执行被调函数，逐轮检查经过的循环不变式，包括嵌套调用内的不变式。检查保留当前状态，普通断言留给 modular。modular 使用被调函数的规约，在边界检查资源并产生断言与循环归纳义务。
- 只有声明时，先固定调用者保留的资源，构造一个可能的返回值和资源变化。inline 路径上的后续结果以这个选择确实满足前后件为前提。modular 必须对规约允许的结果成立。当后继只区分某个观测时，可以证明这个观测覆盖了所有相关结果。单次选中的结果不能代替这个证明。
- 共享证明时核对原始目标、变量解释、布局、依赖和证明环境。每条原始义务仍有自己的结果。反例也要检查触发它的入口和路径条件。一个绑定失败不能排除其余绑定。
- 两路都通过才得 `PASS`，有有效反证才得 `FAIL`。`INVALID` 表示实参和初始内存与前件冲突。`UNKNOWN` 表示执行或证明尚未完成。实现判定率为 `(PASS + FAIL) / 全部输入`。测试使用 Auto，未调用 ITP。

### 同一个资源分解贯穿入口、调用与出口

一个单元按地址和存储类型标识。宽度为 `w` 的元素，在基址 `p + i*w` 上取第 `j` 项，统一化为 `p + (i+j)*w`。在确有需求的地方切开区间，写入仅需相应类型的权限，读取还需要值。匹配消耗这个单元，并保留剩余部分。区间重叠、缺少权限或类型不兼容不能凭数值相等通过。[正反控制](../tests/test_call_subregions.py)覆盖子区间、不同根及错误存储类型。

若边界断言隐藏一个递归模型，固定一个索引，其余索引全称量化，尝试首个无参构造子。若每个递归分支都给出更小的见证，而分支守卫又排除了该见证的基例，归纳就能证明当前模型只能处于基例。基例占用的堆仍需证明。只有原始断言蕴涵了目标，才可结束这个边界的检查。[形式化推导](../paper/theory/ResourceCuts.v)给出该规则对良基关系的条件，也说明复用一份证明两次时为什么仍需两份分离的资源。

出口先用实际返回值解等式，再从终态的有类型连续单元恢复隐藏列表。若结果要求某个元素出现在序列中，枚举它在已知序列中的位置，同时检查对应前缀和后缀。重复元素的不同位置可满足不同的条件。嵌套视图和展开后的每个单元一起在原堆上核验，避免把同一单元同时用于满足外层和内层的所有权。详见[出口测试](../tests/test_exit_readback.py)和[递归归纳测试](../tests/test_auto_spatial_folding.py)。

### 三个仍未通过的关系调用

[独立投影实验](../paper/evidence/cuts-projection.json)从两路执行器报告中的 `unresolved_call_permission` 出发。联合报告若只能确定执行未完成，也保留原始错误码。审计逐路核对完整清单。11 个分支中 6 个闭合了纯逻辑投影，另 5 个没有得到候选。

从调用前后的同一关系识别不变列和变化列。按类型对齐已知列，通过键找出其余列的候选值，整行置换，保留重复项的次数。不同键值对应同一数据时也保留其位置。每个键唯一确定一行时，键的任一置换可以提升为整行置换。一个键有多个可选值时，这个方法可能漏解，见[证明与反例](../paper/theory/JoinedColumns.v)。实验限制为 32 行、16 列、4096 个搜索节点和 256 个候选。

三次输入各有 1、2、24 个候选，Rocq 分别选择第 1、1、12 个，再单独核验每个选择对应的 3 条入口和 5 条出口纯条件。9 个扰动命题均获反证。相同输入的两路只计一次。发布的类型和绑定可以重建搜索顺序、所选命题和扰动脚本。重新调用内核还需要原始证明上下文。

这三次输入都来自 `p149`。比较器、容量、所有者的抽象视图以及调用者保留的帧仍需一起验证。主表保留三次 `UNKNOWN`。选择一个合法排列也不能直接给出 modular 的全称保证。

## 余下的 83 个输入

按成本加深之后，每个未决输入只计入一行。若有一条分支缺绑定，归入绑定组。仍缺权限的输入归入权限组。只有两路都没有其他阻碍时才归入证明组。统计来自[两路结果](../paper/evidence/cuts-c-main.csv)、[原始故障与绑定](../benchmark/formaleval/cuts.csv)和[未决义务](../paper/evidence/cuts-automation.json)。

| 首个需要解决的问题 | QCP | FormalEval | 共计 |
| --- | ---: | ---: | ---: |
| 只剩原始 VC | 26 | 1 | 27 |
| 调用规约或注解需要绑定 | 15 | 0 | 15 |
| 无法确认合法入口 | 3 | 11 | 14 |
| 缺少读取权限，可能还需证明 VC | 8 | 0 | 8 |
| 循环深度不足 | 0 | 6 | 6 |
| 没有候选或候选被拒绝 | 4 | 2 | 6 |
| 回调缺规约或返回类型不支持 | 4 | 0 | 4 |
| 外部调用的关系和堆未能同时匹配 | 0 | 3 | 3 |
| 合计 | 60 | 23 | 83 |

**下一步应优先做整次调用的堆蕴涵证明。** 27 个只剩证明的输入中，26 个有堆蕴涵，只有 6 个只需处理这一种 VC。把 425 条 VC 的两路来源合并后，8 个输入各剩至多 5 条，共 28 条。另一个输入单独占 123 条。若只按初始目标数估计，前一组用很少的证明就有机会完成更多测试。目标数和证明难度不成正比，还需要结合实测的编译和求解时间调度。

在这 425 条中，250 条在编译后仍有未闭合的证明目标，108 条未获调度（集中在 2 个输入），43 条超时，23 条无适用规则，1 条只有诊断。**凡是有超时或未获调度目标的输入，都还存在其他已经尝试却未能证明的目标。** 即使这 151 条一律通过，按当前其余目标的结果也无法新增一次双路通过。

具体做法是按入口、调用点、原始前提和布局分组，提取共同的堆分解。先以所有目标约束同一组逻辑变量，再将代换和帧分别送回 QCP 产生的原始 VC。对后继只观测部分结果的调用，先求足以决定这些观测的条件。若需要所有后继都成立，必须检查覆盖性。对只缺逻辑函数定义的情况，先寻找两种让原命题真值相反的解释。若有这样的证据，继续盲目加深搜索不会从现有假设推出所缺事实。[解释依赖实验](../paper/evidence/cuts-extern-sensitivity.json)对 18 个未决目标尝试两种解释，其中 2 个可证明真值随解释而变。

[正向核对](../paper/evidence/cuts-vcs.csv)中，5 条旧目标按相同标识得到证明，316 条仍未决，76 条内容或上下文有变，24 条失去直接对应。[反向核对](../paper/evidence/cuts-reverse.csv)中，5 条原先通过的目标重新未决，另有 72 条变更、35 条未匹配。目标消失和目标得到证明分开计数。

## 运行时间与复用

主实验在同一台 Apple M5 Pro 上使用三个工作进程。首轮墙钟从 1,858.81 秒增加到 1,916.29 秒，含子进程的 CPU 时间从 5,943.17 秒增加到 6,095.40 秒。两次测量都有其他实验并发。计时覆盖 761 个直接 C 捕获和 4 个数值回调入口。结果表用[另外运行的 4 个回调 C 驱动](../paper/evidence/cuts-callbacks.json)替换相应数值入口。两种表示都未决，回调补跑和下列分项实验不计入主实验耗时。

[循环上限实验](../paper/evidence/cuts-depth.json)把触及 64 轮限制的 12 个输入统一加深到 2,048 轮，6 个通过、4 个超时、2 个无法确认入口重放，累计 531.21 秒。[按成本加深](../paper/evidence/cuts-scheduled.json)要求每路已通过或在 30/32 秒以内耗尽初始轮数，选中 6 个输入，均通过，累计 51.34 秒。[公开命令复核](../paper/evidence/cuts-cli.json)重新执行 `run --main`，选择和判定都一致。

[定义加载](../paper/evidence/cuts-definitions.json)对 1,474 次请求重放，缓存将解析次数从 1,386 降至 175，耗时节省约 0.20 秒。[入口证明](../paper/evidence/cuts-admissions.json)用 398 次编译完成 796 次成功请求。入口之后的[编译记录](../paper/evidence/cuts-requests.json)中，855 次原始证明请求复用了 113 次，326 次目标转换复用了 71 次。

[固定 11 个输入的复用对照](../paper/evidence/cuts-cost.json)只切换入口后的证明共享，依赖复用保持开启。按前一版中两路各有一条内核证明的通过作业筛选，每套语料按作业名的 SHA-256 顺序取前三个。每次启动新进程，顺序为关、开、开、关。两次各避免 6 次证明编译和 4 次目标转换，补回重复请求后全部 48 份输入和编译结果对应。耗时中位数从 89.28 秒降至 76.22 秒，CPU 时间从 99.34 秒降至 86.56 秒。这一对照隔离了可复用作业的收益，无法据此外推整个语料的加速比。

## 与 Fulminate 对照

[FormalEval 逐条对照](../benchmark/comparison/cuts/formaleval.csv)复用已保存的 Fulminate 原生运行、负控和补充配置记录，本轮重跑 TeSpec。相同代码要求去掉注解、空白和预处理指令后，函数签名、主体和局部辅助定义的 C 记号一致。两种规约的数学语义仍可能不同。

| 匹配条件 | 输入 | 原生判定 | 补充配置判定 | TeSpec 首轮判定 | 首轮无效 | 首轮未决 | 加深后判定 | 加深后未决 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 有两种规约 | 273 | 80 | 150 | 263 | 5 | 5 | 265 | 3 |
| 相同代码 | 209 | 47 | 111 | 201 | 4 | 4 | 202 | 3 |

相同代码的 209 个输入中，原生 Fulminate 有 160 次构建失败、2 次异常退出。双方首轮都有判定的 46 个结论全部一致，加深后 47 个全部一致。只看原生能够启动的 49 次，Fulminate 各阶段合计 28.5 秒，TeSpec 对应的 20 个作业合计 214.47 秒，包含两路执行和证明。构建失败和逻辑未决属于不同环节，不能用两者的差额衡量逻辑表达能力。

[链接记录](../benchmark/comparison/cuts/links.csv)中，原生链接缺分配函数的 25 次调用都通过了双路检查。补充配置有 17 次明确缺排序函数，TeSpec 根据关系和资源规约完成判定。这里的优势是能够在函数没有可链接实现时证明后继所需的性质。字符串排序的 3 个输入则需要尚未闭合的堆关系。

### 45 组 CN–QCP 对照

[1,505 对结果](../benchmark/comparison/cuts/legacy.csv)与上一版逐行一致。45 组中有 44 组满足配对条件，共 1,493 次不同的 QCP 调用。TeSpec 有 1,086 个通过、390 个失败、29 个执行安全诊断。双进程耗时从 1,063.52 秒增至 1,156.72 秒。将注解移植到在用 CN 工具链后，Fulminate 有 1,093 个通过、412 个失败。双方都有规约判定的 1,476 对全部一致。

[安全复查](../benchmark/comparison/cuts/legacy.json)中，UBSan 复现 9 次有符号整数溢出和 1 次空指针读取。静态分析识别了一个未初始化读取，涉及 3 对。另有 16 对的首个动作是 14 次读取和 2 次写入。指针指向调用者保留的活单元，前件 `emp` 给被调方空堆。一个类型化存储至少覆盖其首字节。空堆与调用者保留的堆分离，因而无法提供访问权限。见[形式化证明](../paper/theory/FramedAccess.v)。

[变更前后件的对照](../benchmark/comparison/cuts/access.json)要求首个动作是无条件解引用实参，两路同一位置、同一访问类型，捕获的帧确实提供该单元。16 对只还原原始前件时都报告后件失败，两者一起还原则全部通过。这个实验确定了访问权限缺失，仍保留原始 29 个诊断，未将任一项补记为规约失败。

移植版在这里有更多规约判定。原生 CN 在 1,505 对中有 372 次能启动，282 次还满足相同代码条件。这 282 对中，双方给出规约判定的 259 对有 256 对一致，3 对涉及无符号回绕。补入模 `2^32` 的整数语义后可消除差异。两个比较中，注解是否移植会影响能否运行，算术和所有权语义会影响判定，均需要单独报告。

## 复核与重跑

在仓库根目录运行以下命令。前两项从发布的证据重算实验统计及论文两张主表。最后一项重新检查形式化证明和 PDF。

```sh
python3 paper/scripts/audit-observations.py --series cuts
python3 paper/scripts/check-call-tables.py
bash paper/build-popl.sh
```

从 C 重新生成原始报告时，[输入清单和实验环境](streams.md#复核与重跑)与[上一轮](joint.md#复核与重跑)相同。`$OLD` 是上一轮的原始报告目录，`$OLD.log` 为当时的计时日志。`$NEW`、`$DATA` 和 `$ALL` 使用新目录。`$CN` 保存 Fulminate 原始执行及负控，`$FORMAL_EVAL` 为题库根目录。启用与原始报告相同的 Fulminate 工具环境。原始报告需要保留驱动、编译依赖及证明脚本。请使用可信的本地报告。`$OLD` 对应 `joint` 的全量运行。重试和解释依赖实验单独保存，不修改主实验的报告。

```sh
set -eu
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
b=tools/benchmark
ev="$DATA/paper/evidence"
tables="$DATA/benchmark/comparison/cuts"
mkdir -p "$ev" "$tables"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series cuts --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series cuts "$OLD" "$NEW" "$DATA"
done
python3 - "$ev/cuts-reverse.csv" "$QCP" "$FE" "$DATA" <<'PYDATA'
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
  python3 "$b/automation.py" "$NEW" "$DATA" --series cuts --repeat "$DATA/repeat"
else
  python3 "$b/automation.py" "$NEW" "$DATA" --series cuts
fi
python3 "$b/paired_admissions.py" "$NEW" "$ev/cuts-admissions.json"
python3 "$b/binding_evidence.py" "$NEW" "$DATA" --series cuts
python3 "$b/paired_requests.py" "$NEW" "$ev/cuts-requests.json"
python3 "$b/extern_sensitivity.py" "$NEW" "$ev/cuts-reverse.csv" "$ev/cuts-extern-sensitivity.json"
python3 "$b/effect_reuse.py" "$ev/cuts-cost.json" --qcp "$QCP" --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" --paired-requests --proof-ms 20000 \
  --tasks fe/p100_make_a_pile fe/p121_solutions fe/p124_valid_date qcp/479 qcp/469 qcp/769
python3 "$b/definition_reuse.py" "$NEW" "$ev/cuts-definitions.json"
python3 "$b/ground_rejections.py" "$NEW" "$ev/cuts-rejections.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/cuts-callbacks.json"
for trial in scheduled depth; do
  flag=
  if [ "$trial" = scheduled ]; then flag=--fit-timeout; fi
  python3 "$b/depth_study.py" "$DATA/$trial" --retry-from "$NEW" --qcp "$QCP" \
    --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" $flag
  cp "$DATA/$trial/depth.json" "$ev/cuts-$trial.json"
done
python3 "$b/cli_depth.py" "$NEW" "$ev/cuts-depth.json" "$DATA/cli"
cp "$DATA/cli/cli.json" "$ev/cuts-cli.json"
python3 "$b/driver_panel.py" --data "$DATA" --series cuts
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 "$b/closed_projection.py" "$NEW" "$ev/cuts-projection.json"
python3 "$b/access_audit.py" "$ALL" --panel "$tables/legacy.csv" \
  --controls "$DATA/controls" --output "$tables/access.json"
python3 paper/scripts/audit-observations.py --series cuts --data "$DATA"
python3 paper/scripts/check-call-tables.py --data "$DATA"
```
