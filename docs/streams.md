# 从 C 调用到规约判定

[765 个 C main 逐项结果](../paper/evidence/streams-c-main.csv) · [论文](../paper/popl.pdf) · [上轮](modules.md) · [QCP 398](../regression/qcp-398/streams.csv) · [FormalEval 147 题](../benchmark/formaleval/streams.csv) · [配对对照](../benchmark/comparison/streams/formaleval.csv)

**169 个原先被外部声明阻断的输入都得到了具体返回和终态。** 其中 156 个通过双路检查，上轮是 148 个。其余 13 个已经有合法的外部调用效果，仍需要证明客户端的性质，或让 modular 在预算内完成符号执行。

## 自动检查了多少

统计单位是一个指定规约和一个输入。测试从 C `main` 运行到目标调用，捕获实参和内存，不读取归档的逻辑值或类型提示。inline 在实际到达的循环头检查不变式，进入有实现的被调函数。modular 检查调用规约、断言和归纳条件。联合通过要求同一入口、inline 完整退出和两路通过。单路经核实的反例可以确定联合失败。计数截止到 Auto 完成，未用人工或模型补证。

下表按通过 / 失败 / 未决排列。退出只统计有返回与终态、已核验外部效果的 inline 执行。外部调用一行是 FormalEval 的子集。

| 首轮实际 C 入口 | 退出 | inline | modular | 联合 |
| --- | ---: | ---: | ---: | ---: |
| QCP 398 | 361 | 332 / 6 / 60 | 320 / 5 / 73 | 309 / 7 / 82 |
| FormalEval 367 | 322 | 315 / 0 / 52 | 308 / 0 / 59 | 306 / 0 / 61 |
| 共 765 | 683 | 647 / 6 / 112 | 628 / 5 / 132 | 615 / 7 / 143 |
| 外部调用 169 | 169 | 162 / 0 / 7 | 157 / 0 / 12 | 156 / 0 / 13 |

为了保留与历史版本的逐项比较，另保留 761 个 C 入口加 4 个数值回调的固定输入口径。首轮的 761 个 C 入口在两种口径间共用。另 4 个入口在[专门实验](../paper/evidence/streams-callbacks.json)中恢复了[历史驱动](../regression/qcp-398/callbacks/manifest.json)，在 Wasm 实例内捕获有类型的函数符号。4 次都达到调用点，8 路检查都未进入函数体，3 次缺回调行为的证明，1 次无法确定数学函数。它们在两种口径下均为联合未决。数值口径中有一路 modular 未启动，论文的跨版本表保留了这项差别。

| 固定输入 | QCP 判定 | FormalEval 判定 | 全题判定 | 总判定 | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: |
| [上轮](../paper/evidence/modules.json) | 311 / 398 | 297 / 367 | 111 / 147 | 608 / 765 | 157 |
| [本轮](../paper/evidence/streams.json) | 316 / 398 | 306 / 367 | 113 / 147 | 622 / 765 | 143 |
| [整套复跑](../paper/evidence/streams-repeat.json) | 316 / 398 | 309 / 367 | 115 / 147 | 625 / 765 | 140 |

首轮新增的 14 个判定在上轮都已有具体退出。5 个原先仅缺 inline，7 个仅缺 modular，2 个两路都缺。上轮 601 个 PASS 和 7 个 FAIL 全部保留，未确认新的规约失败。整套复跑保留首轮全部判定和 683 次具体退出，返回值与终态摘要逐条一致，另有 3 个输入通过。第二轮没有重跑额外的 4 个历史回调驱动，C 合表的 `repeat_paired` 相应留空。两轮详表分别见 [QCP](../regression/qcp-398/streams-repeat.csv) 和 [FormalEval](../benchmark/formaleval/streams-repeat.csv)。

## 先优化哪一步

优先按**阻碍一个输入获得判定的条件**排队。一个输入可能有数百条未决 VC。只完成其中几百条，最后一条仍会挡住结论。[按输入归并](../tools/benchmark/automation.py)先求两路未决原因的并集，再按整题合并。审计输出 `joint_blockers` 给出完整分布。

1. **先处理只差一侧的输入。** 首轮 143 个未决里，31 个只有 inline 通过，13 个只有 modular 通过。其余 99 个两路都未通过。单侧未决的 44 个中，29 个只缺剩余证明。全部 143 个中有 43 个仅剩证明。建议按缺失的最后一项证明安排自动化预算。
2. **入口绑定要保留存在量词。** 19 个输入、9 道题在尝试证明候选入口时被编译器拒绝。现有证据只说明该次证明没有成功。后续应在固定 C 实参和内存上联合求解逻辑量、资源范围与调用者保留的帧。要报告无合法入口，需要反驳存在任意满足条件的逻辑绑定。[早期独立入口复核](../benchmark/formaleval/structured/README.md)说明了前件冲突与观察范围不符的区别。举例来说，4 个输入使用 `&&`，数学谓词要求 `and`。另有 2 个输入的终止零在声明长度之外，应该留在调用者的帧里。这两类失败需要的证据不同。
3. **有出口时，检查剩下的调用关系。** 外部子集中的 13 个未决，8 个只缺证明，4 个只有入口证明后的 modular 超时，1 个同时有这两类问题。在这一组继续增加外部返回候选，不能补上已选定路径的客户端证明。

### 对同一次调用分别证明选择和覆盖

QCP 提供调用前的资源、后件允许的变化和调用者保留的帧。inline 选择一个满足后件的结果。modular 需要覆盖每个许可结果。假如一个分支保证 `r = f(a)`，可以先在原数学定义下求出候选 `b`，再让 QCP 对该次应用生成独立的 `f(a) = b` 证明义务。排除一个要求 `f(a) = c` 的分支则需要证明 `f(a) ≠ c`。被替换的是调用者需要的观察，其他资源和见证仍留在该分支。守卫没有核验完时，依赖它的通过和反例都不能成为结论。[实现范围](auto.md#调用者只需要一个标量时) · [形式化](../paper/theory/DependencySlice.v)

169 个输入共 435 次动态外部调用。322 次本地核验，43 次借用未变资源，3 次另证入口，45 次另证纯后件，22 次同时核验资源与候选结果。没有遗留未核验的 inline 外部效果。

[标量消融](../paper/evidence/streams-scalars.json)选取上轮已证明入口、随后 modular 超时的全部 16 个外部输入。复用捕获的调用，单进程逐个启动，交替两种顺序。关闭候选时 16 个再次超时。开启时 11 个生成完整 VC，7 个通过，4 个共剩 5 条返回 VC，另外 5 个仍超时。1,301 条 VC 中 136 条需要追加证明，Rocq 核验 131 条，包含 59 条整数和 52 条布尔守卫。合计耗时从 567.3 秒降至 431.4 秒。这个实验独立于主实验，按单输入启动，不覆盖主表。

[全量守卫](../paper/evidence/streams-projections.json)中，27 个 modular 输入实际使用 209 次投影，204 条守卫经过内核核验，1 条仍未决，另有 4 次在生成证明根前中断。这两个输入均为 UNKNOWN。故意改动一个整数、翻转一个布尔值，另在 [6 个序列输入](../paper/evidence/streams-words.json)中各改一个元素。8 次都真的使用了错误值，没有一次放行。

### 证明依赖与效率

[解析复用](../paper/evidence/streams-definitions.json)在 1,440 个请求上得到相同的环境或拒绝原因。实际解析从 1,330 次减到 171 次，两轮中位耗时从 1.48 秒降到 1.06 秒。证明依赖按定义内容、导入作用域、编译器、对象和依赖闭包复用。

| 工作量 | 辅助编译 | 目标编译 | 中位耗时 | 中位 CPU 秒 |
| --- | ---: | ---: | ---: | ---: |
| [5 个调用](../paper/evidence/streams-reuse.json) | 96 → 6 | 33 → 33 | 90.68 → 49.88 秒 | 103.55 → 53.28 |
| [分层抽取 11 个调用](../paper/evidence/streams-sample.json) | 418 → 31 | 54 → 58 | 333.85 → 118.75 秒 | 553.53 → 149.62 |

每组共跑四次，依次关闭、开启、开启、关闭复用，每次用新进程，证明组上限为 60 秒。第一组的目标、证明脚本及编译结果逐项一致。第二组的逐 VC 判定和退出一致，但证明尝试次数不同，只比较同一批输入的成本。

[声明裁剪](../paper/evidence/streams-slicing.json)在上轮所有符合条件、至少 4 MiB 的 5 份大模块上固定 Auto 和每组 20 秒预算。完整编译时两轮都超时。按证明根取依赖闭包后，源码从 59.95 MB 减到 6.17 MB，471 个 VC 中有 351 个两轮均获证，平均含超时成本从 180.3 秒降到 119.4 秒。[单独编译原文并核对保留引用](../paper/evidence/streams-origins.json)覆盖 5 份消融模块和主实验获证的 46 份投影模块。共 6 个样本出现跨编译对象字节差异，再次编译时引用记录和类型输出一致。

[原始 VC 对照](../paper/evidence/streams-vcs.csv)中，上轮 917 条未决查询里，522 条在原位置不再出现，210 条目标或上下文变化，185 条完全相同且仍未决。[反向对照](../paper/evidence/streams-reverse.csv)统计本轮 573 条未决查询，其中 6 条过去有证明、本轮超时，串行复跑恢复了 4 条。不能将 917 和 573 的差直接当成补齐的原始证明数。

**整套运行仍有额外成本。** 上轮、首轮和独立复跑的用户与系统 CPU 合计分别为 7,452、9,609、7,754 秒。把未决输入的代价也计入，每个判定分别需 12.3、15.4、12.4 CPU 秒。两轮新实验都经历了系统休眠，首轮另有并行测量任务，原始墙钟读数 6,331 和 3,327 秒只供复核。局部复用显著减少了编译，本轮没有证明全套加速。

[统一扩展循环预算](../paper/evidence/streams-depth.json)将所有 12 个触及上限的输入从 64 轮提高到 2,048 轮。6 个双路通过，4 个在入口证明后超时，2 个释放局部数组权限失败且 modular 仍有未决证明。额外成本 553 秒。若将这一规则作为首轮未决后的统一重试，合计判定 628/765，剩 137 个 UNKNOWN。该数不并入固定预算主表。

## 与 Fulminate 对照

复用的是已存档的原生 Fulminate 运行和负控。TeSpec 用新执行器重跑。两者按目标、输入和程序身份关联。原生构建失败、异常退出、运行时契约失败、TeSpec 安全诊断和逻辑未决分别统计。

| FormalEval 首轮 | 原始 Fulminate 有判定 | 补充配置有判定 | TeSpec 有判定 | TeSpec 未决 |
| --- | ---: | ---: | ---: | ---: |
| 双方均有规约 273 | 80 | 150 | 249 | 24 |
| C 代码匹配 209 | 47 | 111 | 189 | 20 |

在同代码输入上，原版 Fulminate 有 160 次构建失败和 2 次异常停止。46 次共同判定全部相符，TeSpec 单独判定 143 次，Fulminate 单独判定 1 次，双方都无判定 19 次。统一加深循环后，TeSpec 覆盖 47/47 个原生判定和 111/111 个补充配置判定。覆盖不意味着结果相同，补充配置有 4 次资源泄漏诊断与 TeSpec 通过冲突，见[作用域实验](../benchmark/comparison/effects/README.md)。

[链接诊断](../benchmark/comparison/streams/links.csv)中，原版的 25 个同代码链接失败都涉及路径中实际用数学规约构造结果的操作。TeSpec 在全部 25 个输入上双路通过。对原版成功启动的 49 个输入，Fulminate 各阶段累计 28.5 秒，TeSpec 的 20 个对应作业两路累计 348.9 秒，后者还包含符号执行和证明。构建失败不能解释为逻辑不可判定。

[原有 45 组](../benchmark/comparison/streams/legacy.csv)共 1,505 对、1,493 次不同的 QCP 调用。1,086 次通过、390 次失败与适配后的 CN 一致，另有 29 个安全诊断。两端均为零联合 UNKNOWN。缺失实现时能观察到覆盖收益。在这一组上，联合 UNKNOWN 已经无法再降低。

## 复核与重跑

主实验的上轮基线是 [共享证明模块](modules.md)。本轮执行代码在 TeSpec `656f3c2de7`，执行器源码为 sac `2d59d7c18d9d92e2de1b3f025c93472b43466f53`，SMT 为 `2cb25d2e32f48a069cac28c4b1942fc8c756ab65`。本机 Release 和 [Linux 发行二进制](../bin/tespec-symexec.build.json)由这份源码构建。主实验及对照使用的本机二进制 SHA-256 见[主表](../paper/evidence/streams.json)。

用仓库内的可移植记录核对统计，运行以下命令。审计逐项核对来源、标识、证明根和计数。重新编译定理需要 Rocq 8.20.1，排版需要 Tectonic。

```sh
python3 paper/scripts/audit-observations.py --series streams
bash paper/build-popl.sh
```

重做测量要保留原始作业、证明文件和编译器。按[驱动生成步骤](main-study.md#复跑)准备 `$QCP` 和 `$FE` 两个入口清单，按[配对步骤](../benchmark/comparison/effects/README.md)准备独立的 CN 运行记录。`$OLD` 和 `$OLD_ALL` 分别是上轮主实验和 CN 配对的原始作业目录。`$EXE` 和 `$RUNTIME` 指向同一平台的执行器和 QCIP 运行目录。`$NEW`、`$ALL`、`$DATA` 使用新路径。

```sh
b=tools/benchmark
ev="$DATA/paper/evidence"
mkdir -p "$ev"
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series streams --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
python3 "$b/branch_queries.py" --series streams "$OLD" "$NEW" "$DATA"
python3 "$b/entry_recovery.py" --series streams "$OLD" "$NEW" "$DATA"
python3 "$b/automation.py" "$NEW" "$DATA" --series streams
python3 "$b/callback_study.py" "$DATA/callbacks" --qcp "$QCP" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/callbacks/callbacks.json" "$ev/streams-callbacks.json"
python3 "$b/depth_study.py" "$DATA/depth" --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
cp "$DATA/depth/depth.json" "$ev/streams-depth.json"
python3 "$b/word_controls.py" "$NEW" "$DATA/words"
cp "$DATA/words/words.json" "$ev/streams-words.json"
python3 "$b/projection_controls.py" "$NEW" "$DATA/projections"
cp "$DATA/projections/projections.json" "$ev/streams-projections.json"
python3 "$b/projection_study.py" "$OLD" "$DATA/slicing" --compact "$ev/streams-slicing.json"
python3 "$b/definition_reuse.py" "$NEW" "$ev/streams-definitions.json"
python3 "$b/effect_reuse.py" "$ev/streams-sample.json" --workload --repeats 2 --proof-ms 60000 \
  --sample-per-suite 3 --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
python3 "$b/effect_reuse.py" "$ev/streams-reuse.json" --repeats 2 --proof-ms 60000 --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" --tasks fe/p090_next_smallest fe/p013_greatest_common_divisor
```

第二轮使用相同程序、预算和三个工作进程。以下命令把它存到独立的 `$SECOND` 目录，仍与同一个 `$OLD` 比较。`$FROZEN` 保存实验使用的运行时代码和二进制。复核标量消融时，新旧版本应能访问相同的原始作业路径及证明依赖。

```sh
/usr/bin/time -p python3 "$b/main_study.py" "$SECOND" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$SECOND.log" 2>&1
r="$DATA/replication"
python3 "$b/effect_study.py" --series streams --before "$OLD" --after "$SECOND" \
  --before-time "$OLD.log" --after-time "$SECOND.log" --out "$r"
for d in regression/qcp-398 benchmark/formaleval; do
  cp "$r/$d/streams.csv" "$DATA/$d/streams-repeat.csv"
done
for f in .json -vcs.csv -reverse.csv; do
  cp "$r/paper/evidence/streams$f" "$ev/streams-repeat$f"
done
python3 "$b/driver_panel.py" --data "$DATA"
python3 "$b/projection_origins.py" "$DATA/slicing" "$NEW" "$DATA/origins"
cp "$DATA/origins/origins.json" "$ev/streams-origins.json"
mkdir -p "$FROZEN/study/runtime" "$FROZEN/release/bin"
cp -R spectest "$FROZEN/study/"
cp -R runtime/tespec "$FROZEN/study/runtime/"
cp "$EXE" "$FROZEN/release/bin/symexec"
cp "$EXE.build.json" "$FROZEN/release/bin/symexec.build.json"
(cd "$FROZEN/study" && find spectest runtime/tespec -type f \( -name '*.v' -o -name '*.py' \) \
  | LC_ALL=C sort | xargs shasum -a256) >"$FROZEN/study-frozen.sha256"
python3 "$b/scalar_ablation.py" "$OLD" "$FROZEN" "$DATA/scalar"
cp "$DATA/scalar/scalars.json" "$ev/streams-scalars.json"
```

`depth_study.py` 默认覆盖此前预选的输入。加 `--retry-from "$NEW"` 按当轮实际的循环展开限制选择未决输入，审计会核对两组是否相同。如果出现过去已证明而本轮超时的相同 VC，可用 `main_study.py` 将涉及的全部作业限定为一个工作进程复跑，再给 `automation.py` 加 `--repeat` 和复跑目录。独立复跑不覆盖主实验。

加载 CN 配套环境，`$CN` 下应有 `fe` 和 `primary` 两个实验目录。`$FORMAL_EVAL` 指向固定的 FormalEval 检出，`$RECEIPT` 是 CN 工具链构建记录。

```sh
tables="$DATA/benchmark/comparison/streams"
mkdir -p "$tables"
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" --jobs 2 --memory-scope caller
python3 "$b/owned_evidence.py" "$OLD_ALL" "$ALL" "$ev/streams-owned.json"
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series streams --data "$DATA"
```
