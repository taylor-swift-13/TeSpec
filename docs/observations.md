# 从 C 调用恢复见证，检查外部效果和客户端 VC

在[上轮实验](effect-study.md)固定的 169 个 FormalEval 外部调用输入中，**162 个获得完整执行，116 个双路通过**。最初的障碍只在 3 个输入上仍然出现。剩下的主要开销在核验给定结果后产生的证明义务。

## 三轮对照

[逐条 QCP 结果](../regression/qcp-398/observations.csv) · [逐条 FormalEval 结果](../benchmark/formaleval/observations.csv) · [汇总、迁移矩阵和摘要](../paper/evidence/observations.json) · [论文](../paper/popl.pdf)

最初版本已提供双路检查。上轮加入外部效果见证、单项守卫、调用者帧和证明依赖复用。本轮增加按层恢复递归见证、使用实际地址和类型、按值对象读回、后置分支选择及一次调用的两项独立守卫。每条记录使用同一份 C 程序和规约，未提供归档逻辑变量、类型答案或预期结果。统计 Auto 结果，未计入可选 ITP 后续重放。

| 语料 | 量 | 最初 | 上轮 | 本轮 |
| --- | --- | ---: | ---: | ---: |
| 外部调用子集 169 | 完整退出 | 0 | 156 | 162 |
| | 双路通过 | 0 | 114 | 116 |
| | 联合 UNKNOWN | 169 | 55 | 53 |
| FormalEval 全部 367 个输入 | 完整退出 | 128 | 284 | 291 |
| | 双路通过 | 126 | 240 | 243 |
| | 联合 UNKNOWN | 241 | 127 | 124 |
| | 全部输入都得到判定的题目 | 46/147 | 86/147 | 86/147 |
| QCP 回归 398 | 完整退出 | 347 | 348 | 351 |
| | 联合 PASS / FAIL | 284 / 7 | 285 / 7 | 285 / 7 |
| | 联合 UNKNOWN | 107 | 106 | 106 |

联合通过要求同一合法入口、完整 inline 退出且两路通过。联合失败可以来自一路已确认的反例。规约与给定执行不一致，并不直接说明应该修程序还是改规约。完整退出要求返回值、终态和所选外部结果已核验，客户端证明可以未完成。

| 本轮 | 检查 | PASS | FAIL | UNKNOWN | 未运行 |
| --- | --- | ---: | ---: | ---: | ---: |
| 394 个 QCP C 驱动 | inline | 299 | 6 | 89 | 0 |
| | modular | 313 | 5 | 76 | 0 |
| | 联合 | 285 | 7 | 102 | 0 |
| 4 个仅保留数值的回调绑定 | inline | 0 | 0 | 4 | 0 |
| | modular | 0 | 0 | 3 | 1 |
| | 联合 | 0 | 0 | 4 | 0 |
| 367 个 FormalEval C 驱动 | inline | 255 | 0 | 112 | 0 |
| | modular | 249 | 0 | 118 | 0 |
| | 联合 | 243 | 0 | 124 | 0 |

**输入核对。** 394 个 QCP 驱动和 367 个 FormalEval 驱动全部成功捕获。QCP 中原有的 6 份外部实现保持不变。编号 1035、1049、1050、1077 缺可调用的回调符号，仅以旧绑定重放。它们不计入 C 驱动结果。所有 761 个可用驱动和上轮逐字节相同，759 个入口快照相同。209、210 按值传参，原来的驱动已登记原对象。现在捕获结果额外包含形参副本。这两例返回值仍为 7，终态多出调用方原来持有的两个字段。其余共同完成的 346 个 QCP 和 284 个 FormalEval 退出观测完全一致。QCP 122、340、342 从绑定或注解阶段前进到证明阶段，首次留下 inline 布局摘要。任何两个都存在但不相同的布局摘要都会被比较脚本拒绝。

## 哪一步还缺证据

**169 个历史输入。** 166 个有候选返回，4 个缺调用证明，162 个完整退出。完整退出中 35 个 inline 仍有 VC，6 个 modular 入口未决，5 个 modular 仍有 VC，116 个联合通过。另 3 个仍卡在符号外部结果。按调用事件统计，共 428 次候选，其中 322 次直接验证，43 次借用资源，3 次单独验证入口，44 次单独验证出口，16 次要同时证明资源拆分和出口。一个输入中的多次调用只计一次测试。

**147 道题。** 上轮全部 240 个联合通过均保留。新增 3 个联合通过都来自同一字符搜索客户端。对应外部规约只承诺指针是否为空和数组内容保持不变。用已有地址作候选后，还要证明命中条件和完整的内存关系。第四个输入通过 inline，modular 的客户端证明仍未完成。另一个客户端的 3 个输入现在能通过双项守卫进入终态，但客户端 VC 仍未闭合。169 个历史输入按最初运行固定，新增的 3 个联合通过有 2 个在该子集内。

**下一步的收益。** 两套基准合计 230 个 UNKNOWN，107 个已经有完整退出。按第一个障碍统计，其中 82 个是 inline 剩余 VC，10 个是 modular 剩余 VC，7 个是 modular 入口问题，另有 8 个 modular 权限、帧或返回类型问题。应先让同一个 QCP 原始目标跨归约、证明和重放保持相同的定义环境，再针对未闭合的子目标工作。

| 剩余 inline 证明 | QCP | FormalEval |
| --- | ---: | ---: |
| 第一个证明批次保留开放目标 | 36 | 0 |
| 编译器拒绝生成的证明 | 4 | 25 |
| 证明超时 | 6 | 14 |
| 其他原始目标仍需判定 | 0 | 1 |
| 合计 | 46 | 40 |

此表按全部 86 条以 inline 剩余 VC 为首个障碍的输入统计，含 4 个守卫待证的候选。后备归约器另有自己的拒绝原因。43 个出现 `unverified_definition_import`，31 个出现 `unsupported_definition_context`，12 个出现 `unsupported_vernacular_in_auxiliary_proof`。两个阶段可能在同一输入都遇到阻碍，不能相加。首先保留已成功加载的数学定义和原始证明依赖，按开放目标建立最小依赖集合。对超时目标先统计规范化与原始证明各自的成本，避免扩大搜索预算掩盖重复工作。

## 运行时间

两个语料合计的墙钟从 2,283.87 秒降到 2,139.49 秒，下降 6.3%。两轮均为 3 个作业进程，每个作业两路可并行，包含驱动捕获。在同一台机器上还运行了其他实验，单次差值不能直接归因于某个优化。

| 累计作业秒 | 上轮 | 本轮 |
| --- | ---: | ---: |
| QCP 回归 | 2,670.54 | 2,404.13 |
| FormalEval | 4,051.71 | 3,895.10 |
| FormalEval 每个联合判定的摊销秒数 | 16.88 | 16.03 |

## 复用是否改变证明

关闭和开启依赖复用各两轮，每轮新进程，一个工作进程，顺序为关、开、开、关。下表时间取两次中位数。辅助编译包含定义、证明库和命名空间探测，原始目标每轮仍各自编译。每组都要求入口、实例、两路判定、逐项 VC、证明脚本和编译返回码一致。含重定位头文件的作业，从原始声明和布局重建后逐字节核验，再把临时目录前缀替换成固定标记用于比较。

| 工作量 | 辅助编译次数 | 原始目标编译次数 | 墙钟秒 | CPU 秒 |
|---|---:|---:|---:|---:|
| [固定两个任务，5 个调用](../paper/evidence/observations-reuse.json) | 96 → 6 | 33 → 33 | 60.75 → 30.54 | 71.58 → 34.56 |
| [跨基准 6 个作业，11 个调用](../paper/evidence/observations-sample.json) | 418 → 31 | 58 → 58 | 227.57 → 77.83 | 381.32 → 103.69 |

第二组从上版有内核判定的 98 个 QCP 作业和 119 个 FormalEval 作业抽取。按 `suite/task` 的 UTF-8 字节计算 SHA-256，每套取摘要最小的三个作业，保留这些作业的全部输入。11 个调用的墙钟中位数减少 65.8%。这是一组控制了证明工作量的消融，不能把降幅直接外推到整个基准。

## 与 Fulminate 对照

[FormalEval 配对](../benchmark/comparison/observations/formaleval.csv) · [统计](../benchmark/comparison/observations/formaleval.json) · [链接诊断和实际调用交集](../benchmark/comparison/observations/links.csv)

110 道题有 CN 配对，覆盖 273 个共同输入。严格层要求去掉规约、空白和预处理指令后，函数签名、主体与局部辅助函数的 C 记号一致，保留 82 道题的 209 个输入。规约可能不同。下面比较端到端能给出 PASS 或 FAIL 的数量，CN 无法构建单列，不能称为逻辑 UNKNOWN。

| 同一份 C 代码，209 个输入 | 有判定 | 构建失败 | 异常退出 | UNKNOWN |
| --- | ---: | ---: | ---: | ---: |
| Fulminate 原版 | 47 | 160 | 2 | — |
| Fulminate 补充配置 | 111 | 88 | 10 | — |
| TeSpec 上轮 | 147 | 0 | 0 | 62 |
| TeSpec 本轮 | 150 | 0 | 0 | 59 |

原版有判定的 47 个中，46 个共同判定且一致，另 1 个 TeSpec 未决。原版有 25 个同代码的链接失败，缺失符号均与 TeSpec 实际采用规约效果的函数有交集。其中 25 个得到完整退出，24 个双路通过。补充配置提供可推导的整数逻辑参数并尝试修复生成代码，98 个共同判定中 94 个一致。[先前的独立实验](../benchmark/comparison/effects/README.md)定位了其余 4 个输入的局部变量生命周期问题。扩大到全部 273 个共同输入，原版给出 80 个判定，补充配置 150 个，TeSpec 从 201 增至 204 个。

### CN–QCP 归档

从 45 个来源组的 1,561 条调用记录中，按[预先审查的配对规则](../benchmark/comparison/effects/coverage/README.md)保留 44 组的 1,505 对。重复使用同一 QCP 输入的配对仍按对计数。实际重新执行 1,493 个不同的 C 调用，全部捕获成功。保留原始 CN 和移植版的运行记录，按程序和输入重新核对。两次 TeSpec 测量均使用 `caller`。

| 1,505 对 | PASS | FAIL | UNKNOWN | ERROR | 安全诊断 | 插桩或链接失败 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TeSpec 上轮 | 767 | 390 | 223 | 96 | 29 | 0 |
| TeSpec 本轮 | 1,052 | 390 | 34 | 0 | 29 | 0 |
| CN 原版 | 266 | 106 | — | — | — | 1,133 |
| CN 移植版 | 1,093 | 412 | 0 | 0 | — | 0 |

TeSpec 的 1,442 个规约判定和移植版全部一致。34 个 UNKNOWN 在移植版都是 PASS。29 个安全诊断中移植版给出 7 个 PASS 和 22 个 FAIL。TeSpec 用 `CRASH` 单列这些诊断，不能拿它们充当相同的规约判定。原版 CN 在 372 对上运行，另有 1,126 次插桩失败和 7 次链接失败。仅看能启动的 372 对，TeSpec 两路结果逐条复现了[上轮的配对结论和差异分析](../benchmark/comparison/effects/README.md)。

1,033 对通过了更严格的 C 代码一致性检查，本轮得到 607 PASS、390 FAIL、7 UNKNOWN、29 个安全诊断。上轮的 UNKNOWN 为 28。原版 CN 和 TeSpec 在其中 259 对上均给出规约判定，256 对一致。其余三对是无符号加法的回绕语义差异。移植版在该子集仍有更高的判定覆盖率。

**新增判定来自哪里。** 216 个 UNKNOWN 和 69 个 ERROR 变成 PASS，另有 27 个 ERROR 变成 UNKNOWN。没有丢失旧判定。新增 285 个判定来自 8 组，其中 150 个来自同一组按值传入的记录。这 150 对的 C 驱动没有改变，采集结果现在显式区分原对象和副本。其余 1,355 对的入口摘要逐项一致，新增 135 个判定。按整组全部给出 PASS 或 FAIL 统计，覆盖率从 29/44 提高到 33/44。

**还差什么。** 10 个输入停在入口，其中 7 个入口目标找不到适用的证明策略，3 个入口证明成立后无法继续执行被调契约。其余有 6 个嵌套调用的逻辑绑定未闭合、10 个外部调用仍缺具体结果、8 个客户端 VC 未闭合。最后一类中有 6 个 inline 已通过。逐项见[配对表](../benchmark/comparison/observations/legacy.csv)与[统计和诊断](../benchmark/comparison/observations/legacy.json)。

同样使用两个工作进程，1,493 次独立调用的墙钟时间从 950.84 秒增加到 1,191.66 秒，完整退出从 1,146 增到 1,439。两版每个完整退出的摊销时间均约为 0.83 秒。所有未决输入的时间均已计入，耗时受同时运行的实验影响。

## 从一次调用构造证据

[外部声明](../examples/call-effects/choice.c)允许在闭区间内任选一个整数，或者返回 12。[驱动](../examples/call-effects/bounds.c)传入 3，客户端要求恰好返回 3。inline 在区间端点得到一次合法执行。modular 还要检查 12，因此这个例子的结果是 `PASS/FAIL`。同一驱动能同时检查某一次调用和客户端对外部规约的依赖。

1. 在 C 调用点读出实参、已注册对象和指针关系。按值形参有独立的存储。[结构体示例](../examples/by-value/main.c)先更新字段，再按值传入。Auto 从布局和字段恢复逻辑变量，把 `e.key` 和 `e.mark` 分别绑定到 22 和 3。
2. 每轮优先用当前有地址、有类型的单元恢复见证，把结果代回剩余谓词。一个单元只能消费一次。后面才可求值的纯条件保留到见证齐全时检查。未交给被调方的资源留在调用者帧。
3. 对只有声明的调用，枚举后置分支和候选。比较端点、已有地址、有限序列与区间方程可以提供见证。没有内存授权时，得到一个地址也不能解引用它。可归约的条件就地验证，其余条件继续用 QCP 的原始证明义务核验。
4. 同次调用的资源拆分和后置关系分别编号。循环里同一行调用的每次执行也分别编号。守卫未闭合时，依赖这个候选的成功或反例都不能确认。modular 保留原声明允许的其他行为。
5. 对按值返回的对象，先在退出状态的副本中按声明布局读出字段，再代入 `Ensure`。返回对象的临时地址不参与比较。字段中保存的指针和调用者帧中的地址仍按原值比较。修改预期回放值只会造成回放不一致，无法改变读到的值。

### 有哪些保证

- [递归见证恢复](../paper/theory/ObservedCells.v)要求非末层消费新单元。给定 `m` 个单元，一条路径最多选择 `m+1` 层规则。若每次读取的地址已知，值已知或可绑定，且最后能确定所有条件的自由变量，那么任何满足这些要求的有限推导都存在一条可恢复它的分支选择序列。有限预算的搜索可能选错分支。
- [守卫与原始 VC](../paper/theory/GuardedChoices.v)把每一个动态调用的两项证据与原始命题对应。证明依赖原始 VC 的语义对应性和检查器在所用目标上的可靠性。只检查编号不同和状态为 `VALID` 仍可能得到无效结论。
- [按值对象](../paper/theory/RecordReadback.v)给出字段读出和剩余堆分割的充要条件。可隐藏的只有私有副本的位置。
- [完整覆盖](../paper/theory/ObservationBasis.v)对固定入口和资源划分刻画了何时有限个出口能替代所有允许的出口。能描述精确堆的后续断言可以区分两个不同的可见结果。普通的单次成功没有这种覆盖保证。

上述结论从解析后的逻辑和已确定的布局出发。C 前端、VC 生成、原始命题的关联和外部决策器仍在信任边界内。[实现范围](auto.md#只有声明的外部调用)列出搜索预算和调用记录格式。

## 复核

执行器源码为 sac 的 `8f80c0dc8e7b8bf541b8f21086ab4655e4d65baf`，SMT 为 `2cb25d2e32f48a069cac28c4b1942fc8c756ab65`。正式实验使用原生 Release 版本。仓库配套的 Linux 构建及其校验值见[构建记录](../bin/tespec-symexec.build.json)。两个平台的文件哈希不同。TeSpec 的执行和检查代码冻结于 `41d5bb06e6`，上一轮结果对应[原始实验](effect-study.md)。版本对照使用同一 C 输入清单、同一调用者堆口径和同样的逐题限制。

实验后，`34e261556d` 修复了从报告重新导出按值对象的逻辑。重新生成的 394 份 QCP 驱动与本轮实验使用的文件逐字节一致。再次捕获 761 个 C 驱动后，与上轮对照依然只有 209、210 两个入口快照不同。

```sh
python3 paper/scripts/audit-effects.py
python3 paper/scripts/audit-observations.py
bash paper/build-popl.sh
```

要重做实验，按[驱动生成步骤](main-study.md#复跑)准备 `$QCP` 和 `$FE` 两个入口清单，按[配对步骤](../benchmark/comparison/effects/README.md)准备独立的 CN 原始运行记录及其诊断分支。`$OLD` 指上一轮保留原始报告的输出目录。`$EXE` 和 `$RUNTIME` 分别指当前平台的执行器、QCIP 运行目录。各结果目录需使用新路径。

```sh
b=tools/benchmark
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --driver-pairing --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" \
  --jobs 2 --memory-scope caller
python3 "$b/effect_reuse.py" "$DATA/sample.json" --repeats 2 --sample-per-suite 3 \
  --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
python3 "$b/effect_reuse.py" "$DATA/reuse.json" --repeats 2 --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" \
  --tasks fe/p090_next_smallest fe/p013_greatest_common_divisor
```

加载 CN 配套环境后，在 `$CN` 下使用 `fe` 和 `primary` 两个实验目录。`$FORMAL_EVAL` 指向固定的 FormalEval 检出，`$RECEIPT` 是 CN 工具链构建记录。

```sh
tables="$DATA/benchmark/comparison/observations"
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
```
