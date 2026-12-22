# 398 条 QCP 规约的固定输入回归

[逐题结果](results.csv) · [固定输入](references.json) · [统计和构建摘要](results.json) · [来源清单](../qcp-401/manifest.json)

每个原编号对应一个源文件、目标函数、原规约和一份固定输入。具名规约按原名称选择。224 条来自外部 sac 示例，174 条来自 [QCIP 示例](../../runtime/qcip/QCP_examples/)。原编号 359、360、361 的目标函数只有声明，已从现行清单移除。回归集与 [CN–QCP 主实验](../../benchmark/cn-qcp/README.md)分开统计。

## 本轮固定输入对比

上版 inline 通过而 modular 未决的 85 条中，**18 条通过，67 条仍未决**。修正不变式分支选择后，另有 2 条从 FAIL 变为 PASS。上版所有 PASS 都保留。两种策略各运行 398 次，均无 ERROR。

| 策略和轮次 | PASS | FAIL | UNKNOWN | PASS 占比 |
| --- | ---: | ---: | ---: | ---: |
| inline 上版 | 388 | 6 | 4 | 97.5% |
| inline 并发首轮 | 386 | 6 | 6 | 97.0% |
| inline 配对复核后 | 388 | 6 | 4 | 97.5% |
| modular 上版 | 301 | 4 | 93 | 75.6% |
| modular 并发首轮 | 319 | 2 | 77 | 80.2% |
| modular 配对复核后 | 321 | 2 | 75 | 80.7% |

与[上版逐题结果](https://github.com/taylor-swift-13/TeSpec/blob/3fefbf8b5aa10236525d369bb048afbf9a607e8f/regression/qcp-398/results.csv)相比，398 份输入、运行库及 394 份已确认的入口和 inline 具体执行轨迹均一致。两边都未确认的 4 个入口见下文。inline 有 42 条包含外部调用效果。modular 从相同入口独立推演，检查调用契约、断言与不变式，`modular_completed` 仅表示符号推演结束，不产生具体终态。

## 85 条的逐组变化

在 [results.csv](results.csv) 中筛选 `previous_inline=PASS` 且 `previous_modular=UNKNOWN`。每条按上版首要原因计一次。最后一列说明剩余作业卡在哪一步。

| 上版原因 | 条数 | 本轮 PASS | 转为 PASS 的原编号 | 本轮 UNKNOWN |
| --- | ---: | ---: | --- | --- |
| 仍有证明义务 | 32 | 7 | 45、119、290、363、364、758、918 | 25 条仍有证明义务 |
| 缺少调用权限 | 16 | 3 | 464、474、596 | 6 条仍有证明义务，6 条缺少调用权限，1 条边界堆未匹配 |
| 边界堆未匹配 | 13 | 1 | 118 | 5 条缺少读权限，4 条边界堆未匹配，3 条仍有证明义务 |
| 注解变量未绑定 | 13 | 6 | 383、384、831、832、986、987 | 7 条注解变量未绑定 |
| 不变式未覆盖 | 5 | 1 | 128 | 4 条仍有证明义务 |
| 缺少读权限 | 3 | 0 | — | 3 条缺少读权限 |
| 缺少循环不变式 | 2 | 0 | — | 2 条缺少循环不变式 |
| 调用契约返回类型不支持 | 1 | 0 | — | 1 条调用契约返回类型不支持 |

- 检查**调用前提**时，先匹配堆、存在见证和函数指针要求。纯条件暂时无法判定时，将全部剩余合取项保留为原始目标，按打印出的 `partial_solve` 目标名核对。未证明的前提不能作为通过依据。
- 匹配**边界堆和注解**时，先代入固定地址，再读取同类型单元，保留栈槽，按分支求解由局部见证定义的逻辑量。对含抽象谓词的循环边界，可以尝试让不变式拥有全部用户堆。入口和回边仍要证明这个划分。部分作业因此暴露了后续读取需要的权限，仍计 UNKNOWN。
- [Auto](../../docs/auto.md#符号状态下的见证) 求解**符号关系**时，从当前 VC 的前件恢复列表、字段和关系见证，检查同一份堆的全部约束。上表的新增 PASS 中，7 条由原生检查完成，11 条还用 Rocq 检查了 33 个原始目标。证据摘要见 [results.json](results.json) 的 `comparison.modular_new_pass_evidence`。这一标记只覆盖列出的目标，其他 SMT 结果保留原证据等级。

**第 186、1030 条的误判源于分支选择。** 两份规约都显式要求在回边从 `neq` 转到 `eq`。旧执行器仍按 `neq` 检查已自增的两个变量，错误要求更新后的 `y` 等于 50。本轮按指定分支检查 `x > 50` 和 `x == y`，同时验证该分支后续迭代和出口。

## 当前两种策略的差异

| inline ＼ modular | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: |
| PASS | 321 | 0 | 67 |
| FAIL | 0 | 2 | 4 |
| UNKNOWN | 0 | 0 | 4 |

共 75 条 modular UNKNOWN，其中 67 条在 inline 通过。其他 8 条中，196、199、203、204 在 inline 失败，4 条在两边均未确认入口。inline 的 FAIL 为 196、199、203、204、766、926。modular 的 FAIL 为 766、926。

| 当前未决原因 | 全集 | inline 已通过 | inline 已通过的原编号 |
| --- | ---: | ---: | --- |
| 仍有证明义务 | 42 | 38 | 46、47、48、49、187、188、198、242、320、324、325、326、340、342、355、356、372、459、466、476、480、573、578、579、580、583、589、591、597、598、612、717、718、719、819、820、821、976 |
| 缺少读权限 | 8 | 8 | 35、37、40、43、327、339、341、350 |
| 注解变量未绑定 | 7 | 7 | 36、39、42、354、458、465、475 |
| 缺少调用权限 | 6 | 6 | 231、232、460、470、481、594 |
| 边界堆未匹配 | 5 | 5 | 581、613、735、736、737 |
| 函数指针契约未建立 | 4 | 0 | — |
| 缺少循环不变式 | 2 | 2 | 316、317 |
| 调用契约返回类型不支持 | 1 | 1 | 139 |

在 inline 通过而 modular 仍有证明义务的 38 条中，35 条证明策略未能关闭目标、13 条原目标检查超时、2 条原目标引用了当前环境中没有的定义。一条规约可能同时触发几种诊断。逐题表的 `modular_open_vcs` 按 VC 类型计数，`modular_open_diagnostics` 记录每条未决 VC 的原始证明检查结果或未进入检查的状态。UNKNOWN 表示当前证据不足，也可能包含不成立的断言。

**第 198 条有一个反例。** 三次外部调用的契约都只承诺写入值严格介于 0 和 100 之间，断言要求三者之和小于 255。取三个 99，前提都成立而和为 297。用本轮生成的原始 `try_rename2_entail_wit_1` 和空堆单独核对，Rocq 接受了该命题的否定。这个独立诊断未写入求解器。自动报告仍为 UNKNOWN，具体 inline 执行也不能代表契约允许的所有返回状态。

## 历史回归子集

此前有 35 条规约在 inline 中完成具体执行后，Ensure 仍未决。本轮重新核对它们的原始目标摘要和返回证据，仍为 34 PASS、1 FAIL。筛选 `inline_return_evidence` 非空的行可查看这批规约。原始目标、证明及堆反例摘要见 `comparison.return_evidence`。

**第 204 条的反例**来自 `sac/features/rename.c` 的 `try_rename7`。在本次外部调用模型下，三次 `oracle` 把三个节点的 `data` 写成 1，三个 `next` 仍为 0。实际堆含 24 字节。Ensure 只拥有三个 `data`，共 12 字节，且以 `emp` 结束。原始返回目标的另一分支消去三个 `data` 后，还需从 12 字节的 `next` 推出空堆。两项在精确堆语义下均不成立。SMT 模型的绑定、地址、初始化状态和字节均与实际终态匹配。报告标为 `NOT_CHECKED`，此反例没有 Rocq 证书。

## 原先缺少固定 QCP 输入的 33 条

历史列 `previous_fixed_inline` 保留最初 365 份绑定的结果，空白对应后来补齐的 33 份。与上版的同输入比较使用 `previous_inline` 和 `previous_modular`。全部 33 条都向 QCP 提交原函数和原规约。

| 策略 | 确认入口 | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: | ---: |
| inline | 29 | 29 | 0 | 4 |
| modular | 29 | 17 | 0 | 16 |

- 1035、1049、1050、1077 的 `Require` 依赖函数指针契约。前三条使用未提供定义的抽象谓词，1077 需要嵌套函数规约。给定地址只能固定指针值，当前没有把具体回调与这些契约关联起来的证据。两种模式均报告 `unresolved_function_pointer_spec`，不计为进入函数体。
- 121、362–364、1047、1048 在 `externals` 中补充了原文件只声明的被调函数。121 用三个非空节点，362 用三节点链表。363、364 用空表。合并、长度、插入排序和外部标记函数的语句都随输入保存。原目标、原先决条件、后置条件和依赖声明的规约均保留。结果限于给出的依赖和输入，不证明这些依赖的所有调用。

## 重放和复核

在 TeSpec 根目录执行。默认读取 `../sac_c_parser/examples`、`bin/tespec-symexec` 和 `runtime/qcip`。可以用 `--examples`、`--binary`、`--runtime` 指定等价的本机构建。输出目录必须不存在。

```sh
python3 tools/qcp_regression.py --fixed --check
python3 tools/qcp_regression.py --fixed --execution inline --id 121 --verify --output .spectest/one
python3 tools/qcp_regression.py --fixed --execution inline --jobs 5 --output .spectest/inline
python3 tools/qcp_regression.py --fixed --execution modular --jobs 5 --output .spectest/modular
python3 tools/qcp_regression.py --pair .spectest/inline .spectest/modular > .spectest/pair.csv
for mode in inline modular; do
  python3 tools/qcp_regression.py --fixed --execution "$mode" --jobs 1 --verify --id 9 --output ".spectest/serial-$mode"
  python3 tools/qcp_regression.py --fixed --execution "$mode" --jobs 1 --verify --min-timeout-seconds 30 --id 127 --id 737 --id 897 --output ".spectest/retry-$mode"
done
```

`--fixed` 读取 [references.json](references.json) 的一个绑定，拒绝自动补值或换规约。省略它会运行输入生成实验。加 `--verify` 核对已发布的逐题判定、入口摘要及 inline 执行轨迹，已知 FAIL 也应精确复现。输出中的 `comparison.json` 还会与历史 [cases.csv](../qcp-401/cases.csv) 比较，历史输入可以不同。`--pair` 要求两次运行的原编号、执行器、清单、固定输入摘要与时限覆盖参数一致。单题证据在 `runs/<编号>/job.json` 和 `report.json` 中。

- 两边使用同一份 [绑定格式](../../docs/usage-reference.md#自动构造具体初态)。88 条显式提供了完整内存单元，其余从已固定的实参、逻辑值和原规约建立堆。入口摘要覆盖这些值、具名规约、目标布局、分支、实际初始堆和补充的依赖。轨迹摘要还覆盖实际执行观察。结果表列出了入口与终态单元数和实际返回值，`null` 表示无返回值，空白表示没有观察到完整执行。未确认入口时不填写摘要。
- inline 关闭边界和断言 VC，modular 固定开启两项。默认循环及调用深度上限各 16，原生时限 6 秒，SMT 2 秒，Rocq 20 秒。186、242、598、1030 的循环上限为 128。242 的全局数组循环和 591 的滑动窗口分别用 180 秒与 60 秒的原生时限。首轮预算都由同一输入表给出。
- 首轮与复核后判定不同的编号，inline 为 737、897，modular 为 127、897。按上版口径，9 用相同预算单进程复核，127、737、897 提高到 30 秒原生时限单进程复核。两种策略使用相同的复核清单，逐题表保留首轮结果和实际时限。
- 实测使用 macOS arm64 Release，交付二进制为 Linux x86-64。两者由 sac `a7789bf25c4e` 和 SMT `2cb25d2e32f4` 构建。二进制、运行库和结果文件的摘要见 [results.json](results.json)。
