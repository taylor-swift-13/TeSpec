# 398 条 QCP 规约的固定输入回归

[逐题结果](results.csv) · [固定输入](references.json) · [统计和构建摘要](results.json) · [来源清单](../qcp-401/manifest.json)

每个原编号对应一个源文件、目标函数、原规约和一份固定输入。具名规约按原名称选择。224 条来自外部 sac 示例，174 条来自 [QCIP 示例](../../runtime/qcip/QCP_examples/)。原编号 359、360、361 的目标函数只有声明，已从现行清单移除。回归集与 [CN–QCP 主实验](../../benchmark/cn-qcp/README.md)分开统计。

## 2026-12-27 声明测试与原始 VC 重放

[声明逐题结果](contracts.csv) · [前版与重复实验](declaration-comparison.csv) · [成对见证](variations.json) · [历史入口和出口观测](observations.json) · [冻结 VC 前后对照](projection.csv) · [判定方法](../../docs/contract-testing.md)

以下测试只用 Auto。前端读取规约和布局，不执行函数体，不载入外部函数实现。每行是一种独立查询。[上版结果](https://github.com/taylor-swift-13/TeSpec/blob/0767fae167db6bdc9dcdae31298964601407eebe/regression/qcp-398/contracts.csv)按原编号、源文件、目标函数和规约名对齐。四项查询和三项扰动的已有判定全部保留。

| 查询 | 分母 | 上版已判定 | 本版已判定 | 有解 | 排除 | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| unbound，不给输入，寻找同一入口的两个输出 | 398 | 265 | 315 | 137 | 178 | 83 |
| open，固定输入，寻找至少一个输出 | 398 | 259 | 288 | 288 | 0 | 110 |
| vary，固定输入，寻找同一入口的两个输出 | 398 | 273 | 317 | 95 | 222 | 81 |
| observed，给出历史输入输出，判断是否允许 | 394 | 258 | 287 | 281 | 6 | 107 |

### 哪些结论需要完整展开

unbound 由 66.6% 提高到 79.1%。原来 133 条 UNKNOWN 中，20 条给出了同一入口的两个不同结果，30 条排除了这种可能。按 `*_partial` 统计，185 条在完整翻译下得出结论，另有 64 条从精确子关系取得见证，66 条由必要条件排除。vary 对应为 270、16、31 条。完整翻译也能先在子关系上找到见证，不能仅凭 `lower_sat` 判断是否还有未覆盖区域。

在 288 条 open 有解的规约中，95 条找到同一入口的两个结果，193 条在每个完整入口至多允许一个结果。另有 29 条只能排除成对结果，尚未证明存在性。unbound 和 vary 各有 41 和 2 对见证只在浮点零的符号上不同。多种结果可能符合接口设计。

### 同版消融

保持构造子、全局对象、原语解释、求解预算和搜索策略一致。[对照表](declaration-comparison.csv)中的 `without_summaries` 同时关闭空间摘要、纯关系依赖和由它们识别的有限折叠求值，`without_spatial` 只关闭空间摘要。两列均为 unbound。

| 配置 | 找到一对 | 排除一对 | UNKNOWN | 判定 |
| --- | ---: | ---: | ---: | ---: |
| 关闭两类分析 | 131 | 167 | 100 | 298 |
| 保留纯关系分析 | 137 | 178 | 83 | 315 |
| 全部开启 | 137 | 178 | 83 | 315 |

纯关系分析恢复 6 对见证和 11 条排除。其余 33 条增量在关闭两类分析时已出现。空间分析在本组无输入查询中没有额外改变判定。对有观测的删除单元实验，空间分析额外排除 2 条，详见 `without_spatial_drop_cell`。逐题表的 `unbound_folds` 和 `unbound_dependencies` 记录可用摘要数，不能据此反推因果贡献。

### 未决与历史观测

unbound 剩余 83 条按首个诊断分组。47 条的逻辑绑定类型暂不支持，10 条的量词或区间界未具体化，7 条缺数组长度，5 条含多态参数。其余为纯函数 3、断言格式 3、签名 2、证明命令 2、非有限列表 2、项语法 1、定义上下文 1。详细原因见 `unbound_reason`。这轮无超时。

observed 只使用 394 次完整 inline 轨迹，其余 4 条留空。6 次排除对应原来的 6 次 inline FAIL。在 281 条已接受的历史观测上，每次只改一个量。翻转整数返回值最低位得到 15 条有解、116 条排除、15 条未决。翻转最低地址整数单元最低位得到 14、106、10 条。删除第一个单元得到 0、117、13 条。扰动共发现 27 条允许不同输出的规约，均包含在 vary 找到的 95 条中。

### 重现

```sh
python3 tools/contract_regression.py .spectest/reads --prototypes-only
python3 tools/contract_regression.py .spectest/contracts --examples ../sac_c_parser/examples --jobs 3
python3 paper/scripts/ablate-predicates.py .spectest/without --examples ../sac_c_parser/examples --jobs 3
python3 paper/scripts/ablate-predicates.py .spectest/without-spatial --only-spatial --examples ../sac_c_parser/examples --jobs 3
python3 paper/scripts/replay-declarations.py .spectest/contracts
python3 paper/scripts/audit-measurements.py
```

首条命令运行 72 个无函数体的受控示例。后三个实验还读取 398 条源文件、固定绑定和历史观测，输出逐题报告、SMT 查询和统计。可用 `--binary` 和 `--runtime` 指定配套构建。unbound 作业仅给出查询类型。最后两条分别以新求解器核对已判定查询及文件哈希、核对归档数据。

使用 macOS Arm64、配套执行器 `57953ea5`、Z3 4.13.3，每次主 SMT 查询预算 2 秒。三轮全批耗时 26.36、23.42、23.74 秒，上版为 25.03、28.43、28.50 秒。归档采用首轮。三轮逐项判定一致。含受控例子的 3,546 份已判定查询重放得到 2,723 个 SAT 和 823 个 UNSAT。重放检查求解结果的一致性。构造子推理规则另有 [Rocq 证明](../../paper/theory/PredicateAnalysis.v)。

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
