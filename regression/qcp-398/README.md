# 398 条 QCP 规约的固定输入回归

[398 条固定输入对照](witnesses.csv) · [含回调的 C 驱动实测](../../paper/evidence/witnesses-c-main.csv) · [实验分析](../../docs/witnesses.md) · [上一轮](observers.csv) · [Scalar 独立复跑](streams-repeat.csv)

[从 C main 启动双路检查](../../docs/main-study.md) · [398 条规约逐项对照](main-study.csv) · [此前的跨调用资源组合实验](composition/README.md)

[逐题结果](results.csv) · [固定输入](references.json) · [统计和构建摘要](results.json) · [来源清单](../qcp-401/manifest.json)

[全域返回值与题意检查](../../benchmark/formaleval/domain/README.md)另行复核了 398 条规约，其中 170 条返回有符号整数。

每个原编号对应一个源文件、目标函数、原规约和一份固定输入。具名规约按原名称选择。224 条来自外部 sac 示例，174 条来自 [QCIP 示例](../../runtime/qcip/QCP_examples/)。原编号 359、360、361 的目标函数只有声明，已从现行清单移除。回归集与 [CN–QCP 主实验](../../benchmark/cn-qcp/README.md)分开统计。

[新版有限循环与闭合谓词回归](finite/README.md)给出原清单和全部差异两组复核、[796 行执行对照](finite/runs.csv)以及[3,184 项声明判定](finite/declarations.csv)。以下各节保留各自原始实验的数据。

## 规约语义测试

[预期语义提取和 56 条分析](expectations/README.md) · [398 条逐项结果](expectations/results.csv) · [候选来源及检查证据](expectations/claims.jsonl)

本轮从任务文本、数学定义和相邻接口提取要求，排除重复声明。56 条中 27 条有候选模型，42 条有不同文本的对照接口，合计覆盖 51 条。新结果与下面的手写要求实验分开统计。

[实验与复现](behavior/README.md) · [逐题对比](behavior/comparison.csv) · [通用性质](behavior/behavior.csv) · [外部要求](behavior/requirements.json) · [查询证据](behavior/evidence.jsonl)

398 条声明在无绑定和固定绑定下的 3,184 项原有判定保持不变。单独搜索固定输入的任一出口，578、583 从未决变为有解。新检查在 9 条声明上核对了 46 组有题面依据的输入，发现 598 拒绝一个答案可表示的合法输入，并复现 6 条声明的返回约束缺失。另用 26 条人为替换验证错误唯一答案的检出能力。

## 输出的存在性与唯一性

[联合实验与复现命令](cardinality/README.md) · [398 条逐题结果](cardinality/results.csv) · [反例](cardinality/empty.json) · [题意与容量复核](cardinality/review.md)

从递归关系构造入口后，无绑定下能确认合法入口的声明从 349 条增至 394 条，固定绑定从 356 条增至 394 条。剩余 4 条要求函数指针契约环境。无绑定下 373 条对每个可见初态都有共同出口，16 条有无出口反例，9 条未决。固定绑定下分别为 386、0、12 条。[共同出口检查](cardinality/realizability.csv)和逐绑定存在性在本组原始规约上逐项一致。两组中对每个逻辑绑定恰好一个出口的分别为 190 和 241。原有 2,225 项声明查询的关系判定逐项一致。

## 2026-12-27 规约缺陷复核

[复核报告与复现步骤](review/README.md) · [163 条逐项判断](review/pairs.csv) · [16 条算法规约的数学复核](algorithms.md)

冻结下述版本重跑，2,225 个判定全部一致。独立题面样例定位 6 条缺少返回要求的声明。浮点边界测试定位 4 条允许 NaN 输入却无合法出口的恒等规约。两项合计 10 条，涉及 3 类问题。零的符号、系数选择和抽象数据的表示差异单列。

## 2026-12-27 声明测试与原始 VC 重放

[声明逐题结果](contracts.csv) · [前版与重复实验](declaration-comparison.csv) · [成对见证](variations.json) · [历史入口和出口观测](observations.json) · [冻结 VC 前后对照](projection.csv) · [判定方法](../../docs/contract-testing.md)

以下实验只用 Auto 读取规约、定义和布局，不执行函数体，也不载入外部函数实现。[上版结果](https://github.com/taylor-swift-13/TeSpec/blob/9f2d9b7c23b43296ac80302eebdc71900325b9f5/regression/qcp-398/contracts.csv)按原编号、来源、函数和规约名对齐。本次冻结能力范围，四项查询和三项扰动合计 2,225 次，逐项结论与上版相同。

| 查询 | 分母 | 上版已判定 | 本版已判定 | 核心准入 | 有解 | 排除 | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| unbound，无输入，寻找同一入口的两个输出 | 398 | 354 | 354 | 91 | 163 | 191 | 44 |
| open，固定输入，寻找至少一个输出 | 398 | 325 | 325 | 195 | 325 | 0 | 73 |
| vary，固定输入，寻找同一入口的两个输出 | 398 | 347 | 347 | 195 | 105 | 242 | 51 |
| observed，给出历史输入输出，判断是否允许 | 394 | 323 | 323 | 195 | 317 | 6 | 71 |

### 核心准入和实际判定

`*_core` 表示归约后的路径能否进入整数核心。查询不存在时留空。未通过的查询在 `*_core_reason` 中保留首个障碍，仍可通过其他规则得到结论。准入检查不读取期望或求解结果。三轮准入标志和结论一致。全部 1,062 次准入查询均在预算内完成，其中包含同一条规约上的不同问题和扰动。

| 双出口查询的判定来源 | 无输入找到一对 | 无输入排除一对 | 固定输入找到一对 | 固定输入排除一对 |
| --- | ---: | ---: | ---: | ---: |
| 可判定整数核心 | 20 | 71 | 68 | 127 |
| 完整归约，浮点 | 53 | 33 | 14 | 72 |
| 完整归约，非线性乘法 | 0 | 9 | 0 | 0 |
| 部分归约，下界见证或上界排除 | 90 | 78 | 23 | 43 |
| 合计 | 163 | 191 | 105 | 242 |

无输入时，91 条通过形式化核心的语法检查，186 条完整归约，354 条实际判定。三个集合依次包含。排除一对表示每个完整入口至多允许一个可区分的输出，存在性需要另查。分支覆盖由 `*_partial` 记录，完整翻译也可先在子关系上找到见证。

第 475 条只尝试了一个长度为 1 的形状，未建立可行入口。出口也未能解释 `Maximality.is_convex_hull`。该查询保留缺口。另有 25 条绑定类型未支持，包括 9 条函数类型、6 条函数别名、3 条非一阶见证、5 条未解析运算、1 条数组资源和 1 条 fp128。其余 18 条包括多态规约 5、断言格式 3，签名、证明命令、有限函数和非有限列表各 2，项语法、定义上下文各 1。详见 `unbound_reason` 和 `unbound_obstacle`。

### 同版消融

同一版本、三名工作进程、相同求解预算。每行独立关闭一组功能。见[逐题对照表](declaration-comparison.csv)。

| 关闭的功能 | 找到一对 | 排除一对 | UNKNOWN | 判定 |
| --- | ---: | ---: | ---: | ---: |
| 空间摘要、纯依赖及其有限折叠求值 | 155 | 169 | 74 | 324 |
| 全部空间摘要 | 163 | 187 | 48 | 350 |
| 多类型归纳关系和积类型数组摘要 | 163 | 187 | 48 | 350 |
| 仅多类型归纳关系摘要 | 163 | 191 | 44 | 354 |
| 对剩余缺口补充有限模型并重放 | 154 | 189 | 55 | 343 |
| 区间与递归分割的次序依赖 | 163 | 186 | 49 | 349 |
| 无 | 163 | 191 | 44 | 354 |

补充有限模型使 9 条查询找到一对，另有 2 条借此建立可行入口后由原规约上界排除。区间次序依赖增加 5 条排除，积类型数组布局增加 4 条排除，其中 1 条同时依赖两者。单独关闭多类型归纳关系摘要不改变无输入结论。[互递归测试](../../tests/test_contract_relations.py)另行检查跨定义传递。删除单元实验中，空间分析合计多排除 8 条，其中 6 条依赖数组布局。逐题表的 `unbound_ground_checks`、`unbound_order_keys` 和 `unbound_operators` 记录入口候选、次序依赖和投影运算符数量。

### 固定输入与历史观测

在 325 条 open 有解的规约中，105 条找到一对，212 条在每个完整入口至多允许一个结果，8 条的唯一性仍未决。另有 30 条只能排除成对结果，尚未证明存在性。unbound 和 vary 各有 41 和 2 对见证只在浮点零的符号上不同。多种结果可能符合接口设计。

observed 使用 394 次完整 inline 轨迹，另 4 条留空。6 次排除与原来的 6 次 inline FAIL 逐项对应。在 317 条已接受的历史观测上，每次只改一个量。翻转整数返回值最低位得到 15 条有解、125 条排除、26 条未决。翻转最低地址整数单元最低位得到 14、119、33 条。删除第一个单元得到 0、153、13 条。扰动共发现 27 条允许不同输出的规约，均包含在 vary 找到的 105 条中。

### 重现

```sh
mkdir -p .spectest
git show 9f2d9b7c23b43296ac80302eebdc71900325b9f5:regression/qcp-398/contracts.csv > .spectest/previous.csv
for run in first second third; do
  python3 tools/contract_regression.py ".spectest/$run" --examples ../sac_c_parser/examples --jobs 3
done
python3 paper/scripts/ablate-predicates.py .spectest/without --examples ../sac_c_parser/examples --jobs 3
for mode in spatial inductive relations ground order; do
  python3 paper/scripts/ablate-predicates.py ".spectest/without-$mode" "--only-$mode" --examples ../sac_c_parser/examples --jobs 3
done
python3 paper/scripts/compare-declarations.py .spectest/previous.csv .spectest/first .spectest/second .spectest/third \
  --without-summaries .spectest/without --without-spatial .spectest/without-spatial \
  --without-inductive .spectest/without-inductive --without-relations .spectest/without-relations \
  --without-ground .spectest/without-ground --without-order .spectest/without-order > .spectest/comparison.csv
python3 paper/scripts/replay-declarations.py .spectest/first
python3 paper/scripts/audit-measurements.py
```

每批运行 72 个无函数体的受控示例，以及 398 条声明和适用的观测扰动。unbound 作业只指定查询类型。可用 `--binary` 和 `--runtime` 指定配套构建。最后两条命令分别用新求解器核对首轮的查询及文件哈希、核对仓库中的归档统计。

macOS Arm64、配套执行器 `57953ea5`、Z3 4.13.3，每次主 SMT 查询预算 2 秒。三轮全批耗时 23.74、24.42、25.69 秒，上版为 31.93、33.45、33.00 秒。中位数从 33.00 秒降至 24.42 秒，降幅 26.0%。归档采用首轮。三轮逐项判定一致。含受控例子的 3,909 份已判定查询重放得到 3,002 个 SAT 和 907 个 UNSAT。重放检查同一编码的求解结果。[Rocq 证明](../../paper/theory/DecisionCore.v)检查路径准入和判定结果。

### 冻结的执行 VC

另对 12 月 26 日已经生成的 796 份报告调用 `spectest.auto_support.assess`。保留原始执行判定，按同一预算串行复核 37 份超时报告。完整有限归约由 inline 248 增至 259，modular 158 增至 203。此处没有重新执行 398 条函数体。以下结果及 results.csv 为原执行批次。

## 2026-12-26 固定输入对比

与[上版逐题结果](https://github.com/taylor-swift-13/TeSpec/blob/8d9035f515f736cd24af788a1312a97d300a24f2/regression/qcp-398/results.csv)比较，全部 398 份绑定、394 份已确认的入口和 inline 完整轨迹保持一致。Auto 对每份绑定同时报告执行结论和[核心支持范围](../../docs/auto.md#自动判定的核心范围)。未进入核心的规约也保留在分母中。

| 模式 | 上版核心 → 本轮完整支持 | 本轮覆盖率 | 超出语言范围 | 证据不完整 | 超出预算 |
| --- | ---: | ---: | ---: | ---: | ---: |
| inline | 248 → 248 | 62.3% | 107 | 36 | 7 |
| modular | 146 → 158 | 39.7% | 153 | 62 | 25 |

两种模式均完成核心检查的规约为 158 条。上版只在运行后独立复核，本轮从正式报告读取 `support`，每条查询都已得到确定答案才计为完整支持。判定 PASS 的作业仍可能依赖扩展证明，FAIL 也可以落在核心范围内。

### 原始空间目标

以前标记为 `unmapped_interface` 的作业已全部恢复归属。空间目标数包含组合目标，每个组合目标还要核对对应的纯路径和辅助定义。用 `previous_<mode>_fragment` 选取上版缺失映射的规约。新旧分类、失败步骤、原因、目标名、诊断和耗时见[逐题表](results.csv)，原始目标摘要、逐个空间目标归属和 SMT 结果见[统计文件](results.json)的 `<mode>.support.spatial_evidence`。

| 模式 | 映射完整 / 原缺失 | 空间目标 | 其中组合目标 | 完整支持 | 超出语言范围 | 证据不完整 | 超出预算 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| inline | 12 / 12 | 44 | 0 | 0 | 6 | 5 | 1 |
| modular | 107 / 107 | 281 | 12 | 12 | 52 | 31 | 12 |

在上述 107 条 modular 作业中，核对完映射后的首个阻塞原因或成功类别如下。

| 核心检查结果 | 规约数 |
| --- | ---: |
| `original_goal_not_loadable` | 31 |
| `unsupported_binder_type` | 25 |
| `unsupported_scalar` | 23 |
| `finite_linear` | 12 |
| `projection_budget` | 11 |
| `unsupported_proposition` | 3 |
| `residual_quantifier` | 1 |
| `solver_unknown` | 1 |

31 条加载失败中，13 条找不到 `sll_shape_lib`，6 条找不到 `dll_shape_lib`，8 条的 `sll_lib` 同时匹配多个文件，4 条在 `|--` 后缺少可解析的项。要继续检查，前两类需要补齐逻辑路径，第三类需要确定唯一的依赖文件，最后一类需要修复原始目标的生成或解析。11 条超过提取预算的作业在逐题表中列出目标文件字节数和原始目标数以及各自上限。

这 107 条里，12 条完整支持的执行结果为 10 PASS、2 FAIL。还有 20 条执行 UNKNOWN，其中 8 条超出可翻译范围、5 条原始目标加载失败、7 条超出预算。归属完整只能保证知道要检查哪些目标。

### 结构准入与查询

通过结构检查后，即使求解超时也保留 `finite_linear`。路径与空间目标分别计数，入口 SAT 已单独确认。整批归约失败时不提交部分查询。每条查询是反例公式，SAT 需要回到原始义务和执行前缀确认，不能直接作为执行失败的依据。

| 模式 | 结构准入规约 | 路径查询 | 空间查询 | UNSAT | SAT | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| inline | 248 | 2143 | 0 | 2137 | 6 | 0 |
| modular | 159 | 406 | 27 | 427 | 5 | 1 |

第 202 和 371 条 modular 在首轮均有一条查询超时。相同预算串行复核后，第 202 条完成，仍有未决查询的编号为 371。第 371 条的正式判定为 PASS，核心检查记为资源超限。另将 SMT 上限从 2 秒调到 30 秒单独诊断第 371 条，三条查询均为 UNSAT，诊断结果未写入正式统计。

### 执行结果

判定率按 (PASS + FAIL) / 398 统计。两个模式均无 ERROR。

| 策略和轮次 | PASS | FAIL | UNKNOWN | 判定率 |
| --- | ---: | ---: | ---: | ---: |
| inline 上版 | 388 | 6 | 4 | 99.0% |
| inline 并发首轮 | 388 | 6 | 4 | 99.0% |
| inline 配对复核后 | 388 | 6 | 4 | 99.0% |
| modular 上版 | 330 | 5 | 63 | 84.2% |
| modular 并发首轮 | 328 | 5 | 65 | 83.7% |
| modular 配对复核后 | 330 | 5 | 63 | 84.2% |

| inline / modular | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: |
| PASS | 330 | 1 | 57 |
| FAIL | 0 | 4 | 2 |
| UNKNOWN | 0 | 0 | 4 |

inline 失败编号为 196、199、203、204、766、926，modular 失败编号为 198、203、204、766、926。第 203、204 条 modular 的反例再次通过原查询和固定内存重放，证据见 `comparison.modular_replayed_models`。两条均未经过 Rocq 内核检查。

### 运行效率

| 策略 | 首轮墙钟秒数，上版 → 本轮 | 最终报告的 Auto 求解秒数之和，上版 → 本轮 | 本轮准入和查询秒数之和 |
| --- | ---: | ---: | ---: |
| inline | 290 → 285 | 411.9 → 359.4 | 272.1 |
| modular | 830 → 831 | 3007.5 → 2882.5 | 247.1 |

首轮从启动到汇总计时，不含串行复核。两次均为每种模式 5 个并发作业。上版的独立核心复核不在首轮内，本轮的准入和重放已经计入首轮。各作业的 `auto_route.wall_seconds` 和 `support.wall_seconds` 分别累加，含并发等待，不能直接与整批墙钟时间相加。两轮负载不同，部分时间与单测重叠。

### 仍然未决的执行

inline 通过而 modular 未决共 57 条。上版其中 28 条留有原始证明义务，未决路径数从 216 变为 213。执行未决的原因和核心准入失败的原因分别统计。

| modular 未决原因 | 全集 | inline 已通过 | inline 已通过的原编号 |
| --- | ---: | ---: | --- |
| 仍有证明义务 | 30 | 28 | 47、48、49、187、188、325、326、355、356、372、459、466、476、480、573、579、580、589、591、598、612、717、718、719、819、820、821、976 |
| 缺少读权限 | 8 | 8 | 35、37、40、43、327、339、341、350 |
| 注解变量未绑定 | 7 | 7 | 36、39、42、354、458、465、475 |
| 缺少调用权限 | 6 | 6 | 231、232、460、470、481、594 |
| 边界堆未匹配 | 5 | 5 | 581、613、735、736、737 |
| 函数指针契约未建立 | 4 | 0 | — |
| 缺少循环不变式 | 2 | 2 | 316、317 |
| 调用契约返回类型不支持 | 1 | 1 | 139 |

## 历史回归子集

此前有 35 条规约在 inline 中完成具体执行后，Ensure 仍未决。本轮重新核对它们的原始目标摘要和返回证据，仍为 34 PASS、1 FAIL。筛选 `inline_return_evidence` 非空的行可查看这批规约。原始目标、证明及堆反例摘要见 `comparison.return_evidence`。

**第 204 条的反例**来自 `sac/features/rename.c` 的 `try_rename7`。在本次外部调用模型下，三次 `oracle` 把三个节点的 `data` 写成 1，三个 `next` 仍为 0。实际堆含 24 字节。Ensure 只拥有三个 `data`，共 12 字节，且以 `emp` 结束。原始返回目标的另一分支消去三个 `data` 后，还需从 12 字节的 `next` 推出空堆。两项在精确堆语义下均不成立。SMT 模型的绑定、地址、初始化状态和字节均与实际终态匹配。报告标为 `NOT_CHECKED`，此反例没有 Rocq 证书。

## 原先缺少固定 QCP 输入的 33 条

历史列 `previous_fixed_inline` 保留最初 365 份绑定的结果，空白对应后来补齐的 33 份。与上版的同输入比较使用 `previous_inline` 和 `previous_modular`。全部 33 条都向 QCP 提交原函数和原规约。

| 策略 | 确认入口 | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: | ---: |
| inline | 29 | 29 | 0 | 4 |
| modular | 29 | 18 | 0 | 15 |

- 1035、1049、1050、1077 的 `Require` 依赖函数指针契约。前三条使用未提供定义的抽象谓词，1077 需要嵌套函数规约。给定地址只能固定指针值，当前没有把具体回调与这些契约关联起来的证据。两种模式均报告 `unresolved_function_pointer_spec`，不计为进入函数体。
- 121、362–364、1047、1048 在 `externals` 中补充了原文件只声明的被调函数。121 用三个非空节点，362 用三节点链表。363、364 用空表。合并、长度、插入排序和外部标记函数的语句都随输入保存。原目标、原先决条件、后置条件和依赖声明的规约均保留。结果限于给出的依赖和输入，不证明这些依赖的所有调用。

## 重放和复核

在 TeSpec 根目录执行。默认读取 `../sac_c_parser/examples`、`bin/tespec-symexec` 和 `runtime/qcip`。可以用 `--examples`、`--binary`、`--runtime` 指定等价的本机构建。输出目录必须不存在。

```sh
python3 tools/qcp_regression.py --fixed --check
python3 tools/qcp_regression.py --fixed --execution inline --id 121 --verify --output .spectest/one
python3 tools/qcp_regression.py --fixed --execution inline --jobs 5 --output .spectest/inline
python3 tools/qcp_regression.py --fixed --execution modular --jobs 5 --output .spectest/modular
python3 -m tools.qcp_fragment .spectest/inline/runs/*/report.json .spectest/modular/runs/*/report.json
python3 tools/qcp_regression.py --pair .spectest/inline .spectest/modular > .spectest/pair.csv
for mode in inline modular; do
  python3 tools/qcp_regression.py --fixed --execution "$mode" --jobs 1 --verify --id 9 --id 121 --id 202 --id 371 --output ".spectest/serial-$mode"
  python3 tools/qcp_regression.py --fixed --execution "$mode" --jobs 1 --verify --min-timeout-seconds 30 --id 127 --id 737 --id 897 --output ".spectest/retry-$mode"
done
```

`--fixed` 读取 [references.json](references.json) 的一个绑定，拒绝自动补值或换规约。省略它会运行输入生成实验。加 `--verify` 核对已发布的逐题判定、入口摘要及 inline 执行轨迹，已知 FAIL 也应精确复现。输出中的 `comparison.json` 还会与历史 [cases.csv](../qcp-401/cases.csv) 比较，历史输入可以不同。`--pair` 要求两次运行的原编号、执行器、清单、固定输入摘要与时限覆盖参数一致。单题证据在 `runs/<编号>/job.json` 和 `report.json` 中。

- 两边使用同一份 [绑定格式](../../docs/usage-reference.md#自动构造具体初态)。88 条显式提供了完整内存单元，其余从已固定的实参、逻辑值和原规约建立堆。入口摘要覆盖这些值、具名规约、目标布局、分支、实际初始堆和补充的依赖。轨迹摘要还覆盖实际执行观察。结果表列出了入口与终态单元数和实际返回值，`null` 表示无返回值，空白表示没有观察到完整执行。未确认入口时不填写摘要。
- inline 关闭边界和断言 VC，modular 固定开启两项。默认循环及调用深度上限各 16，原生时限 6 秒，SMT 2 秒，Rocq 20 秒。186、242、598、1030 的循环上限为 128。242 的全局数组循环和 591 的滑动窗口分别用 180 秒与 60 秒的原生时限。首轮预算都由同一输入表给出。
- 首轮与复核后执行判定发生变化的 modular 编号为 127、897。两种模式沿用原清单，9、121 用同预算单进程复核，127、737、897 提高到 30 秒原生时限。另对独立查询超时的 202、371 两种模式均做同预算串行复核。逐题表保留首轮执行结果和核心状态。
- 实测使用 macOS arm64 Release，交付二进制为 Linux x86-64。两者由 sac `b4fe8f2de437` 和 SMT `2cb25d2e32f4` 构建。二进制、运行库和结果文件的摘要见 [results.json](results.json)。
