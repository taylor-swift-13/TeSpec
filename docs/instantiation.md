# 具体调用、局部见证和自动判定

[论文](../paper/popl.pdf) · [主实验汇总](../paper/evidence/instantiation.json) · [QCP 逐条结果](../regression/qcp-398/instantiation.csv) · [FormalEval 逐条结果](../benchmark/formaleval/instantiation.csv) · [原始 VC 对照](../paper/evidence/instantiation-vcs.csv)

**本轮最有效的改动是用每个程序点的实际前件恢复见证。** 在[最初](main-study.md)遇到符号外部结果的 169 个输入中，[上轮](observations.md)和本轮都获得 162 个可核验的完整退出。返回值和终态观测逐项相同。双路通过从 116 增至 135，另有 34 个 UNKNOWN。新增通过项来自 11 道题，17 个原先卡在 inline 证明，2 个卡在 modular 证明。这个子集在实验前固定，属于 FormalEval 的 367 次调用。

## 原程序、同一入口、两个判断

每格按 PASS / FAIL / UNKNOWN 排列。统计 Auto 的输出。联合通过要求同一合法入口、完整 inline 退出和两路通过。联合失败需要至少一路有经确认的反例。完整退出要求实际返回、终态和相关外部调用守卫都已确认，仍可能有客户端 VC 不能解决。

| 语料和版本 | 完整退出 | inline | modular | 联合 |
| --- | ---: | ---: | ---: | ---: |
| QCP 398，最初 | 347 | 298 / 6 / 94 | 312 / 5 / 80 | 284 / 7 / 107 |
| QCP 398，上轮 | 351 | 299 / 6 / 93 | 313 / 5 / 79 | 285 / 7 / 106 |
| QCP 398，本轮 | 352 | 312 / 6 / 80 | 313 / 5 / 79 | 290 / 7 / 101 |
| FormalEval 367，最初 | 128 | 127 / 0 / 240 | 245 / 0 / 122 | 126 / 0 / 241 |
| FormalEval 367，上轮 | 291 | 255 / 0 / 112 | 249 / 0 / 118 | 243 / 0 / 124 |
| FormalEval 367，本轮 | 291 | 272 / 0 / 95 | 267 / 0 / 100 | 262 / 0 / 105 |
| 外部调用子集 169，最初 | 0 | 0 / 0 / 169 | 117 / 0 / 52 | 0 / 0 / 169 |
| 外部调用子集 169，上轮 | 162 | 127 / 0 / 42 | 121 / 0 / 48 | 116 / 0 / 53 |
| 外部调用子集 169，本轮 | 162 | 144 / 0 / 25 | 139 / 0 / 30 | 135 / 0 / 34 |

398 条 QCP 规约中，394 个 C main 全部成功捕获，联合结果为 290 / 7 / 97。编号 1035、1049、1050、1077 的回调只有数值地址，没有可调用符号。四条用原绑定另行重放，均为联合 UNKNOWN，其中 1050 的 modular 未运行。没有为这四条编造 C 实现。保留原有六个外部实现。FormalEval 的 147 道题共 367 个 C main，全部捕获。新旧两轮的 761 个驱动、入口快照和绑定全部相同，没有向求解器提供归档逻辑值、类型答案或期望输出。

上一轮已有的 535 个联合判定全部保留，新增 24 个通过。两套语料合计自动判定率从 535/765（69.9%）升至 559/765（73.1%）。只计实际 C 驱动则为 559/761（73.5%）。FormalEval 所有示例都已判定的题目从 86 增至 97。QCP 新增 13 个 inline 通过，其中 8 个仍有 modular 证明义务。7 个联合失败均复现，未发现新的已确认反例。

## UNKNOWN 具体停在哪里

| 本轮联合 UNKNOWN | 尚无可核验的退出 | 已退出，inline 未决 | inline 通过，modular 未决 | 总数 |
| --- | ---: | ---: | ---: | ---: |
| QCP | 46 | 34 | 21 | 101 |
| FormalEval | 76 | 19 | 10 | 105 |
| 其中的外部调用子集 | 7 | 18 | 9 | 34 |

- **外部调用子集。** 3 个输入仍缺外部结果，4 个有候选退出但守卫未通过核验。18 个完整退出还需证明 inline 的客户端 VC。另 9 个中，6 个未建立 modular 入口，3 个有剩余 VC。169 个输入共产生 428 次效果候选，直接归约 322 次，原资源借用 43 次，单独检查入口 3 次，单独检查后置关系 44 次，同时检查资源和后置关系 16 次。
- **FormalEval。** 76 个未完成退出中，40 个无法确认具体入口，4 个无法绑定，2 个候选被拒绝，12 个达到展开上限，9 个执行不完整，5 个外部结果仍为符号值，4 个外部守卫未解决。10 个仅 modular 未决的输入中，7 个停在入口，3 个停在证明。
- **QCP。** 46 个未完成退出中，21 个没有具体候选，9 个入口未确认，6 个绑定未定，6 个缺注解绑定，3 个函数指针规约未解析，1 个候选被拒绝。21 个仅 modular 未决的输入中，14 个有剩余 VC，5 个缺读权限，1 个边界帧未确定，1 个调用返回类型超出支持范围。

这 206 个未决输入中，122 个缺少完整退出，84 个已退出。优先解决跨调用的入口资源匹配，特别是如何在保留抽象谓词的同时保存可核对的实际地址与调用者帧。对已完成执行的部分，优先改善原始蕴涵中的共享见证和归纳关系。增加调用候选的数量对后者帮助有限。

## 是否证明了同一个 VC

[逐目标记录](../paper/evidence/instantiation-vcs.csv)以一次 Auto 查询为单位，一个查询可以关联多个证明根。用输入、模式和 VC 编号配对，核对原始目标文件、证明根、依赖内容和已编译对象、布局、参数、逻辑绑定、运行库及完整查询。只对相同查询计入新增证明。

| 上轮未决查询 | 相同且本轮获 Rocq 证明 | 相同且仍未决 | 上下文或目标改变 | 同编号未再出现 |
| --- | ---: | ---: | ---: | ---: |
| QCP 423 | 37 | 361 | 24 | 1 |
| FormalEval 815 | 21 | 356 | 181 | 257 |
| 总计 1,238 | 58 | 717 | 205 | 258 |

58 个目标涉及 36 个输入，其中 37 个为空间蕴涵，21 个为返回条件。上轮 33 个未能完成批量证明，19 个没有适用的策略，6 个曾超时。故不能把全部改善都归因于新策略。717 个仍未决查询中，11 个局部反模型不足以反驳原始目标，保留 UNKNOWN。257 个缺失的 FormalEval 查询集中在一次 modular 的 QCP 执行超过 30 秒，另 1 个来自边界检查推进后 VC 编号的变化。都不计作新增证明。

对超时任务的 4 个 C main 做了[独立重放](../paper/evidence/instantiation-repeat.csv)。相同执行器和入口下重新产生了全部 257 个 modular 查询，原始目标和上下文与上轮相同，均仍为 UNKNOWN。另有 38 个 inline 查询的原始文件与上轮不同。两次运行中有两个输入的 inline 内核证明数量不同，4 个输入的两路判定都保持 UNKNOWN。主表只使用整批运行。

## 运行效率

三进程主实验总耗时从 2,139.49 秒降至 2,066.46 秒，约降低 3.4%。用户和系统 CPU 时间之和从 7,585.73 秒降至 7,346.64 秒。并发环境不同，单次端到端测量不能作为稳定提速的估计。按作业加总，QCP 从 2,404.13 降至 2,366.15 秒，FormalEval 从 3,895.10 降至 3,709.59 秒。把所有未决任务的时间也计入，FormalEval 每个联合判定平均消耗的作业时间从 16.0 降至 14.2 秒。147 个作业中只有 70 个比上轮快。剔除缺失 257 个旧目标的整个任务后，两轮 FormalEval 作业时间合计分别为 3,673.91 和 3,507.41 秒。

### 复用的独立对照

[固定抽样的 11 次调用](../paper/evidence/instantiation-sample.json) · [独立的 5 次调用](../paper/evidence/instantiation-reuse.json) · [定义加载重放](../paper/evidence/instantiation-definitions.json)

| 调用 | 辅助编译关 → 开 | 原始目标编译 | 中位耗时关 → 开 | CPU 秒关 → 开 |
| --- | ---: | ---: | ---: | ---: |
| 11 | 418 → 31 | 58 → 58 | 248.81 → 87.76 | 418.08 → 116.04 |
| 5 | 96 → 6 | 33 → 33 | 65.15 → 35.30 | 76.30 → 39.73 |

抽样使用早期实验中存在内核证明的任务，按任务名 SHA-256 排序，两套语料各取前三个任务并保留全部输入。每个配置使用独立进程，顺序为关、开、开、关。驱动、入口、退出观测、逐个 VC 的判定和实际交给编译器的目标及证明摘要多重集均相同。第一组耗时降低 64.7%，第二组降低 45.8%。一次较低调度优先级的预跑在入口超时，因缺少共同初态未纳入。恢复正常优先级后完整重跑两组。

单独重放 1,427 个带原始目标的定义环境，874 个解析成功，553 个保守拒绝。开关 32 项语法缓存后，两轮的定义、作用域、布局和拒绝原因摘要全部相同。解析次数从 1,316 降至 171，包含逐次内容校验的中位耗时从 3.36 降至 3.08 秒。依赖编译的复用节省了更多时间。

## 与 Fulminate 对照

[FormalEval 配对记录](../benchmark/comparison/instantiation/formaleval.csv) · [统计与耗时](../benchmark/comparison/instantiation/formaleval.json) · [未解析符号与实际外部效果](../benchmark/comparison/instantiation/links.csv)

重跑 TeSpec，把结果与已归档并复核的 Fulminate 原始和补充配置配对。两方使用相同输入，规约语言与执行方式不同。相同 C 要求去掉注解、空白和预处理指令后函数签名、函数体和本地辅助定义的词元一致。构建失败、链接失败、异常退出和未解决的 VC 分开统计。

| FormalEval | 原始 Fulminate 判定 | 补充配置判定 | TeSpec 上轮 | TeSpec 本轮 |
| --- | ---: | ---: | ---: | ---: |
| 有双边规约的 273 次调用 | 80 | 150 | 204 | 213 |
| 其中相同 C 的 209 次调用 | 47 | 111 | 150 | 159 |

相同 C 的 209 次调用中，原始 Fulminate 有 160 个构建或链接失败、2 个异常退出。47 个已有结论中，TeSpec 与其中 46 个一致，另 1 个未决。25 个原始链接失败的输入都能在该次调用所用的外部效果中找到未解析符号，25 个在 QCP 下全部双路通过。补充配置中有 73 个链接失败可这样对应，60 个有完整退出，50 个双路通过。这体现了直接检查外部数学关系的用途，不要求每个符号都有可链接的实现。

补充配置中相同 C 的双方共同判定 98 个，94 个一致。其余 4 个是 CN 端的作用域结束资源诊断，见[独立对照](observations.md#与-fulminate-对照)。覆盖率不代表原生运行速度。相同 C 的原始 CN 各阶段计时合计约 57 秒，TeSpec 双路作业时间合计约 1,899 秒，启动成功的范围与工作量不同。

### 45 组 CN–QCP 配对

[1,505 对逐项结果](../benchmark/comparison/instantiation/legacy.csv) · [阶段耗时、适配结果和安全复查](../benchmark/comparison/instantiation/legacy.json)

45 组中的 44 组有符合条件的配对，1,561 条记录经过来源审查后保留 1,505 对，去重后对应 1,493 次 QCP 调用。新旧两轮的 C main、入口和原 CN 记录都一致。

| 范围与版本 | PASS | FAIL | 安全诊断 | ERROR | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: |
| 全部，上轮 | 1,052 | 390 | 29 | 0 | 34 |
| 全部，本轮 | 1,076 | 390 | 29 | 0 | 10 |
| 相同 C，上轮 | 607 | 390 | 29 | 0 | 7 |
| 相同 C，本轮 | 614 | 390 | 29 | 0 | 0 |

新增 24 个联合通过。10 个涉及递归调用中被遮蔽的栈槽和新分配地址，7 个需要用已有事实验证构造子条件，6 个需要沿字段恢复参数，1 个需要在循环头证明局部蕴涵。全部输入都有规约判定的组从 33 增至 35。双进程批量耗时从 1,191.66 秒上升到 1,265.81 秒。

剩下 10 对中，6 个通过 inline，modular 的抽象前件不足以完成蕴涵。4 个通过 modular，其中 3 个 inline 仍缺外部结果，1 个 inline 仍缺循环头证明。相同 C 的 1,033 对联合 UNKNOWN 为零，inline 单独仍有 8 个 UNKNOWN。不能把单路通过算作联合通过。

Fulminate 原始配置有 372 对进入执行，另有 1,126 对插桩失败和 7 对链接失败。适配已安装版本后，1,505 对全部有规约结论。TeSpec 给出规约结论的 1,466 对与适配版逐项一致。其余 39 对中，10 个 UNKNOWN 在适配版均通过，29 个安全诊断在适配版得到 7 个通过和 22 个失败。这里的 29 个诊断保留原始 `CRASH` 分类。

## 同一份 C 程序怎样产生两类检查

驱动只做 C 初始化和一次目标调用。捕获边界在调用之前。inline 执行目标与可用的被调函数体，逐轮检查实际访问的循环头，包括被调函数内部，普通断言不写入路径。modular 使用同一初态，用规约处理调用，验证中间断言和循环归纳条件。两路都从 QCP 的 VC 出发。统计止于 Auto，包括由 Auto 构造、由 Rocq 核验的证明。没有调用 ITP 生成候选。

**外部效果。** 先从已知地址的有类型单元恢复可读参数，记录交给被调方的资源和调用者帧。一层匹配得到的值代入后续前提。构造子的条件必须能由已有事实推出。后置关系给出候选返回和资源变化。递归分配还要避开所有活跃栈帧里被遮蔽的对象。候选调用可以引导后续执行，所有相关入口和出口守卫核验后才承认该路径。失败的候选不能单独构成反例。

**VC 实例化。** 操作对象是本次程序点的原始蕴涵。匹配资源给出见证建议，可计算的等式可以双向传播，列表拼接通过有限切分求逆。不同位置读取的同名程序变量可以不同，同一组等式里的逻辑变量必须使用同一绑定。每一组候选都要回到原始目标重新验证。若剩余条件能区分两个切分，盲目合并它们就可能漏解。[形式化定理](../paper/theory/LocalWitnesses.v)在可读有限等式上给出按观测投影合并的充要条件。实现保留显式预算，超出预算留为 UNKNOWN。

**反例与作用域。** 一项空间析取被否定时仍需排除其他分支。导入使用声明所在模块的作用域，重导出只传播公开的名字。另有一个跨模块回归说明了为何要区分定义时和使用时的解释。默认自然数下 `0 - 1 = 0` 成立，引用模块打开整数作用域不会改变这个事实。不能确认算术类型时保留原命题。见[作用域正反例](../tests/test_definition_scope.py)。

## 重做实验

基线为[前轮数据](observations.md)，本轮批量检查使用 TeSpec `bc1dd02b2a`、sac `8cf9399bc676ea3ea933e5e9640dbd889c2fb107` 和 SMT `2cb25d2e32f48a069cac28c4b1942fc8c756ab65`。原生 Release 执行器和仓库内的 Linux 构建使用同一源码，各自的哈希见[实验汇总](../paper/evidence/instantiation.json)和[构建记录](../bin/tespec-symexec.build.json)。批量运行期间后续提交完善了数值作用域和 Darwin 的可选证书控制器。批量结果使用冻结版本的时间。用修复前后的加载器逐项比较主实验的 2,196 份带目标的清单，其中 15 份定义环境发生变化，分布在 6 个任务中。另行重跑受影响的 7 次调用，输入、两路判定、已证明 VC 数和退出观测均相同。对照组 2,980 份带目标的清单没有差异。

用仓库内数据复算表格和验证定理可运行以下命令。

```sh
python3 paper/scripts/audit-effects.py
python3 paper/scripts/audit-observations.py
python3 paper/scripts/audit-observations.py --series instantiation
bash paper/build-popl.sh
```

要重做实验，按[驱动生成步骤](main-study.md#复跑)准备 `$QCP` 和 `$FE` 两个入口清单，按[配对步骤](../benchmark/comparison/effects/README.md)准备独立的 CN 原始运行记录及其诊断分支。`$OLD` 指上一轮保留原始报告的输出目录。`$EXE` 和 `$RUNTIME` 分别指当前平台的执行器、QCIP 运行目录。各结果目录需使用新路径。

```sh
b=tools/benchmark
/usr/bin/time -p python3 "$b/main_study.py" "$NEW" --qcp "$QCP" --fe "$FE" \
  --without-hints --callback-fallback --workers 3 --binary "$EXE" --runtime "$RUNTIME" \
  >"$NEW.log" 2>&1
python3 "$b/effect_study.py" --series instantiation --before "$OLD" --after "$NEW" \
  --before-time "$OLD.log" --after-time "$NEW.log" --out "$DATA"
python3 "$b/effects_main.py" "$ALL" --binary "$EXE" --runtime "$RUNTIME" \
  --jobs 2 --memory-scope caller
python3 "$b/definition_reuse.py" "$NEW" "$DATA/paper/evidence/instantiation-definitions.json"
python3 "$b/effect_reuse.py" "$DATA/paper/evidence/instantiation-sample.json" --repeats 2 --sample-per-suite 3 \
  --qcp "$QCP" --fe "$FE" --binary "$EXE" --runtime "$RUNTIME"
python3 "$b/effect_reuse.py" "$DATA/paper/evidence/instantiation-reuse.json" --repeats 2 --fe "$FE" \
  --binary "$EXE" --runtime "$RUNTIME" \
  --tasks fe/p090_next_smallest fe/p013_greatest_common_divisor
```

加载 CN 配套环境后，在 `$CN` 下使用 `fe` 和 `primary` 两个实验目录。`$FORMAL_EVAL` 指向固定的 FormalEval 检出，`$RECEIPT` 是 CN 工具链构建记录。

```sh
tables="$DATA/benchmark/comparison/instantiation"
python3 "$b/effects_comparison.py" "$CN" "$DATA/paired" \
  --root "$FORMAL_EVAL" --receipt "$RECEIPT" --control "$OLD" --latest "$NEW" \
  --legacy-latest "$ALL"
python3 "$b/effects_coverage.py" "$CN/primary" "$ALL" "$tables" --safety "$DATA/safety"
cp "$DATA/paired/formaleval.csv" "$DATA/paired/formaleval.json" "$tables/"
python3 "$b/effect_links.py" "$NEW" "$CN/fe" "$tables"
python3 paper/scripts/audit-observations.py --series instantiation --data "$DATA"
```
