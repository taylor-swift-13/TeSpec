# 在外部调用处证明分支条件

[765 个 C main](../paper/evidence/branches-c-main.csv) · [398 条 QCP 规约](../regression/qcp-398/branches.csv) · [FormalEval 147 题](../benchmark/formaleval/branches.csv) · [上轮](witnesses.md) · [论文](../paper/popl.pdf)

**Auto 直接判定 660/765 个输入（86.27%），比上轮多 8 个，原有判定全部保留。** 其中 7 个 FAIL。上轮与本轮有 706 个共同完成的具体退出，返回值和终态内存摘要逐项一致。本轮的收益来自在原有执行上完成更多证明。

## 自动化程度

每个输入固定一个 C 入口和一条待检规约。三元组依次表示 PASS、FAIL 和 UNKNOWN。最后一行已包含在 FormalEval 中。联合判定按输入计一次。

| C 入口 | 完整退出 | inline | modular | 联合 | 上轮联合未决 |
| --- | ---: | ---: | ---: | ---: | ---: |
| QCP 398 | 373 | 343 / 6 / 49 | 332 / 5 / 61 | 321 / 7 / 70 | 77 |
| FormalEval 367 | 333 | 332 / 0 / 35 | 332 / 0 / 35 | 332 / 0 / 35 | 36 |
| 合计 765 | 706 | 675 / 6 / 84 | 664 / 5 / 96 | 653 / 7 / 105 | 113 |
| 外部调用 169 | 169 | 169 / 0 / 0 | 169 / 0 / 0 | 169 / 0 / 0 | 0 |

[历史口径](../paper/evidence/branches.json)沿用 761 个普通 C 驱动及 4 个数值回调，其中一次 modular 未启动。上表和论文 Full 使用[分开跑的四个 C 回调驱动](../paper/evidence/branches-callbacks.json)替换对应项。四个驱动都能到达调用点，三个缺少函数指针规约，一个缺少逻辑解释，联合结论不变。主实验计时使用历史口径，另跑的回调、消融和加深实验均单列。统计取自交互式兜底前的 Auto 结果。没有调用外部模型补证明。

- 六个新 PASS 来自下标推理，一个来自在分支展开前确定比较结果。还有一个在上轮超时，但上轮单独重跑已通过，不能把它归因于算法。FormalEval 所有示例均可判定的任务从 128 道增至 129 道。
- 最初在外部声明前停止的 169 个输入覆盖 71 道题，本轮仍全部通过。435 次调用中，322 次局部完成，43 次借用并归还资源，3 次单独证明前件，45 次单独证明后件，16 次既借用资源又证明后件，6 次需要证明前后件。
- [原始 VC 对照](../paper/evidence/branches-vcs.csv)逐项核对目标、上下文、逻辑绑定和证明根。上轮 546 个未决查询中，36 个原查询得到证明，478 个仍未决，32 个发生变化。变化项不计为证明成功。[反向核对](../paper/evidence/branches-reverse.csv)覆盖本轮 510 个未决查询。

## 时间和证明复用

| 3 个工作进程，含未决成本 | 上轮 | 本轮 |
| --- | ---: | ---: |
| 联合判定率 | 85.23% | 86.27% |
| 墙钟秒数 | 2,378.31 | 1,963.65 |
| CPU 秒数，含子进程 | 7,502.17 | 6,259.25 |
| 每个判定的 CPU 秒数 | 11.51 | 9.48 |

墙钟减少 17.44%，CPU 减少 16.57%。两轮均有其他任务并行运行。总时间包含检查失败与未决的输入。各作业可以重叠，单个作业的时间差不能直接从总时间中扣除。

[入口证明复用](../paper/evidence/branches-admissions.json)以 398 次成功编译服务了 796 个请求，397 个入口在两路中都通过了内存读回。[冻结定义重放](../paper/evidence/branches-definitions.json)覆盖 1,473 个请求。缓存将解析次数从 1,384 次降至 175 次，耗时中位数从 1.53 秒降到 1.17 秒。每个模块先复核内容摘要，随后复用声明索引。名字解析、调用点的假设和判定结果各自独立。当前更值得优化的是生成的证明数量。

## 从调用关系里提取分支条件

例如，外部声明用关系 `G(x, r)` 约束返回值。调用者先判断 `r == 0`，稍后还可能通过 `r` 读内存或者与另一个指针比较。如果所有合法地址都非空，第一次判断的结果就已经确定。不同地址在后面的读操作中仍然能产生不同的结果。

1. 从 C 入口恢复绑定，QCP 产生调用后的关系和剩余资源。用已确认的入口值实例化关系，保留一个整数槽位作为自由变量。这个槽位可以出现在任意参数位置。指针保留 QCP 原有的地址表示。
2. [关系求值器](../spectest/effect_queries.py)用一个默认隶属值及有限个例外表示整数集合。等式给出单点，取反翻转默认值，合取取交，析取取并。对可确定的有限区间，存在量词取并，全称量词取交。只有非空且测试结果一致的集合才会给出建议。参数最多八个，整数列表、区间和例外集各至多 128 项。空集、结果混合、定义不清或超出求值范围都会放弃建议。
3. 执行器加入分支条件，同时在空堆上产生独立的 QCP 目标。非零要求证明 `~G(x, 0)`，零要求证明 `forall r, G(x, r) -> r = 0`。该目标不能引用刚加入的条件。原始关系、资源和返回值仍在调用者状态内。没能证明的条件阻止受它影响的 PASS 和 FAIL。
4. [Rocq 定理](../paper/theory/BranchProjection.v)对所有允许的返回值和后继堆保持调用轨迹与 modular 的保证。要确认某次实际调用，还需单独验证完整效果的存在。证明不依赖求值器给出正确建议。

[错误输入对照](../tests/test_result_zero.py)同时覆盖两种方向。给同时允许零和非零的关系强行指定任一分支，工具不能证明错误的调用者。给只能走一侧的关系强行指定另一侧，也不能报告伪反例。两个非空地址在下一次比较时仍有两条路径。

## 为什么少生成 VC 能提高自动化程度

[同一执行器的对照](../paper/evidence/branches-zero.json)覆盖实际使用零值建议的所有普通 C 输入。每个输入从已经通过入口证明的同一份 C 程序重放 QCP。控制组对零值请求一律回答未知，其他参数、字值和已有谓词答案保持不变。实验按关、开、开、关执行，启用时核对原始 VC 文件哈希和执行器输出。证明耗时来自[主实验](../paper/evidence/branches-queries.csv)，没有加到这组重放计时里。

| 输入 | 关闭时返回路径 | 开启时返回路径 | 关闭时 VC | 开启时 VC |
| --- | ---: | ---: | ---: | ---: |
| 5 次搜索 | 32 | 1 | 441 | 47 |
| 6 次搜索 | 64 | 1 | 887 | 54 |
| 9 次搜索 | 两次均超时 | 1 | 无完整结果 | 71 |
| 分词任务输入一 | 1 | 1 | 95 | 96 |
| 分词任务输入二 | 2 | 1 | 135 | 99 |
| 分词任务输入三 | 2 | 1 | 86 | 39 |

六个输入总共使用 23 次建议，其中 15 次保留零、8 次保留非零。每次都取得独立的内核证明。两轮中各作业耗时之和的均值从 48.66 秒降到 3.25 秒，包含关掉建议后两次到达 30 秒时限的成本。在已经只有一条路径的输入上，这项优化多产生一个 VC。

前三行是同一题的三个不同输入。此前最慢的一次 modular 检查需要证明 64 个结论相同、路径条件不同的返回目标。六次搜索对应的 Auto 检查从 1,011.49 秒缩短到 24.03 秒，计入了全部新增的零值证明。这道题缺少可配对的 CN 规约，收益只计入 FormalEval 全集。

## 符号元素与有限下标

[下标证明](../spectest/auto_finite_views.py)处理长度已有证明、至多八项、涉及两下标关系的整数列表。它把列表拆成任意符号元素，只对下标做有限分类。前提中的全称式可以在已证明满足条件的点上实例化。要把结论缩小到这些下标，必须证明它们覆盖所有允许的位置。[形式化证明](../paper/theory/GuardReflection.v)给出可靠性，以及前提在范围外恒成立时的反向推导。这个结论针对归约步骤，剩下的算术和空间目标仍可能无法证明。

[固定原始 VC 的对照](../paper/evidence/branches-finite.json)选取上轮所有含适用目标的未决批次，按关闭、开启、开启、关闭的顺序重放，每次清空编译依赖缓存。13 批共 58 条 VC，56 条符合新策略的触发条件。两次关闭都证明了 0 条，两次开启都证明了同样的 30 条。每轮总耗时均值从 174.02 秒降至 102.84 秒。六条受益的规约来自两套语料里的三种相关排序实现。另一个批次的 28 条滑动窗口义务在两种配置下都超时。

## 下一步应该优化什么

[按输入去重](../paper/evidence/branches-automation.json)后，105 个未决输入中，21 个只差 modular，11 个只差 inline，73 个两路都有阻碍。46 个已经具体退出。要提高联合判定数，应优先解决一组输入最后剩下的义务。

1. **让简单证明不再被昂贵的兄弟目标拖累。** 33 个输入只剩原始 VC，共 462 条，其中 296 条记录为超时。只有 6 个输入的全部未决目标都是超时。下一步先从原始根分离共享前提，在同一预算内按依赖分组检查，保留各组已核验的结果。对剩下的目标，单纯延长超时不够。
2. **区分不成立的入口与尚未找到的绑定。** [16 个 FormalEval 入口的反证](../paper/evidence/branches-rejections.json)确认 5 组特定绑定违反 Require。四个示例用了 `&&`，而定义要求单词 `and`。一个示例含负数，前件要求非负。其它绑定仍可能合法，原程序测试维持 UNKNOWN。
3. **按证据分配循环预算。** [统一重跑](../paper/evidence/branches-depth.json)把所有 12 个循环受限输入从 64 轮加到 2,048 轮，6 个通过、4 个超时、2 个无法回收局部数组权限，作业用时之和 522.52 秒。[自动调度](../paper/evidence/branches-scheduled.json)按首次受限执行的时间乘以 32 估算费用，要求仍在 30 秒预算内且另一侧通过或同样符合条件。只选 6 个就获得相同的 6 个通过，合计 53.70 秒。加上这次重跑可判定 **666/765（87.06%）**，剩 99 个 UNKNOWN，FormalEval 全部示例可判定的任务增至 133 道。表中的 `paired_after_schedule` 保留此口径，`paired` 保留首轮。

## 与 Fulminate 对照

[配对记录](../benchmark/comparison/branches/formaleval.csv)沿用原生 Fulminate 的归档运行、矛盾后件负控和补充配置。本轮重新运行 TeSpec 并按相同输入配对。程序相同指去掉注解、预处理指令和空白后，函数签名、函数体与本地辅助定义的 C 记号一致。规约仍可能不同。

| FormalEval | 总输入 | 原生 Fulminate 判定 | 补充配置判定 | TeSpec 首轮 | TeSpec 自动加深后 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 有两种规约 | 273 | 80 | 150 | 262 | 264 |
| 同代码 | 209 | 47 | 111 | 200 | 201 |

在 209 个同代码输入中，原生 Fulminate 有 160 个在构建阶段停止，2 个异常退出。TeSpec 首轮有 9 个 UNKNOWN。原生得到判定的 47 个输入中，46 个首轮结论一致，剩下一个需要 1,101 轮，自动调度后也一致。对[链接器报告缺少分配辅助函数的 25 个输入](../benchmark/comparison/branches/links.csv)，TeSpec 无需对应实现就通过两路检查。

原生能启动的 49 个同代码输入上，Fulminate 各阶段合计用时 28.5 秒，TeSpec 对应的 20 个作业合计 257.4 秒，上轮为 254.2 秒。两者承担的检查不同。TeSpec 在这组输入上仍然更慢。构建失败、异常退出和逻辑 UNKNOWN 不能合并成同一种失败原因。

### 为什么有 29 条安全诊断

[45 组 CN–QCP 对照](../benchmark/comparison/branches/legacy.csv)中，44 组有合格输入。1,505 对来自 1,493 个独立的 QCP 调用。本轮 QCP 执行用时 1,249.84 秒，逐项结论与上轮相同。TeSpec 报告 1,086 个 PASS、390 个 FAIL 和 29 个安全诊断。移植到当前 CN 版本的注解得到 1,093 个 PASS 和 412 个 FAIL。双方共同判定的 1,476 对全部一致。其余 29 对在移植版 CN 中有 7 个 PASS 和 22 个 FAIL。

[对原始驱动的复核](../benchmark/comparison/branches/legacy.json)在去掉插桩的同一份 C 驱动上运行 UBSan 和 Clang 静态分析，核对驱动与编译器哈希。29 条记录涉及 27 个不同驱动，26 条来自构造变体，其余 3 条来自同一个原始示例。

| 现象 | 记录 | 复核依据 |
| --- | ---: | --- |
| 有符号溢出 | 9 | UBSan 复现 |
| 空指针读取 | 1 | UBSan 复现，原生 CN 也报访问失败 |
| 未初始化读取 | 3 | 同一驱动，Clang 静态分析报警 |
| 缺少规约授权 | 16 | 14 读、2 写，原生 CN 全部报访问失败 |

最后一组区分了 C 中存在的内存与规约交给函数的资源。传入地址可以指向驱动中的有效单元，函数却没有获得相应权限。此类问题不能直接算作 C 未定义行为。安全诊断单列，既不补作 Ensure 的 FAIL，也不从分母里删除。

## 复核与重跑

在仓库根目录运行以下命令。前两项从发布的证据重算实验统计及论文两张主表。最后一项重新检查形式化证明和 PDF。

```sh
python3 paper/scripts/audit-observations.py --series branches
python3 paper/scripts/check-call-tables.py
bash paper/build-popl.sh
```

从 C 重新生成原始报告时，[输入清单和实验环境](streams.md#复核与重跑)与[上一轮](witnesses.md#复核与重跑)相同。`$OLD` 是上一轮的原始报告目录。`$NEW`、`$DATA` 和 `$ALL` 使用新目录。`$CN` 保存 Fulminate 原始执行及负控，`$FORMAL_EVAL` 为题库根目录。历史 CSV 无法代替证明脚本或原始 VC。

```sh
set -eu
b=tools/benchmark
ev="$DATA/paper/evidence"
tables="$DATA/benchmark/comparison/branches"
mkdir -p "$ev" "$tables"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series branches --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
for study in branch_queries entry_recovery; do
  python3 "$b/$study.py" --series branches "$OLD" "$NEW" "$DATA"
done
python3 - "$ev/branches-reverse.csv" "$QCP" "$FE" "$DATA" <<'PYDATA'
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
  python3 "$b/automation.py" "$NEW" "$DATA" --series branches --repeat "$DATA/repeat"
else
  python3 "$b/automation.py" "$NEW" "$DATA" --series branches
fi
python3 "$b/paired_admissions.py" "$NEW" "$ev/branches-admissions.json"
python3 "$b/binding_evidence.py" "$NEW" "$DATA" --series branches
python3 "$b/guard_study.py" "$OLD" "$ev/branches-finite.json" --finite
python3 "$b/zero_study.py" "$NEW" "$EXE" "$ev/branches-zero.json"
python3 "$b/definition_reuse.py" "$NEW" "$ev/branches-definitions.json"
python3 "$b/ground_rejections.py" "$NEW" "$ev/branches-rejections.json"
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/branches-callbacks.json"
for trial in scheduled depth; do
  flag=
  if [ "$trial" = scheduled ]; then flag=--fit-timeout; fi
  python3 "$b/depth_study.py" "$DATA/$trial" --retry-from "$NEW" --qcp "$QCP" \
    --fe "$FE" --binary "$EXE" --runtime "$RUNTIME" $flag
  cp "$DATA/$trial/depth.json" "$ev/branches-$trial.json"
done
python3 "$b/driver_panel.py" --data "$DATA" --series branches
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series branches --data "$DATA"
```
