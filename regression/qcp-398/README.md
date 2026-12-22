# 398 条 QCP 规约的固定输入回归

[逐题结果](results.csv) · [固定输入](references.json) · [统计和构建摘要](results.json) · [来源清单](../qcp-401/manifest.json)

每个原编号对应一个源文件、目标函数、原规约和一份固定输入。具名规约按原名称选择。224 条来自外部 sac 示例，174 条来自 [QCIP 示例](../../runtime/qcip/QCP_examples/)。原编号 359、360、361 的目标函数只有声明，已从现行清单移除。回归集与 [CN–QCP 主实验](../../benchmark/cn-qcp/README.md)分开统计。

## 同一份输入的两种执行策略

两个模式各提交 398 个 QCP 作业，均无自动补值。394 条两边确认的入口摘要一致，4 条两边都没有确认入口。所有作业均生成报告，没有 ERROR。inline 完成 394 次具体执行，其中 42 次包含执行器记录的外部调用效果。modular 只确认初始堆，随后生成调用和循环等证明义务，不产生具体返回值或终态内存。

| 策略和轮次 | PASS | FAIL | UNKNOWN | PASS 占比 |
| --- | ---: | ---: | ---: | ---: |
| inline 上版 | 354 | 5 | 39 | 88.9% |
| inline 并发首轮 | 387 | 6 | 5 | 97.2% |
| inline 配对复核后 | 388 | 6 | 4 | 97.5% |
| modular 上版 | 296 | 4 | 98 | 74.4% |
| modular 并发首轮 | 298 | 4 | 96 | 74.9% |
| modular 配对复核后 | 301 | 4 | 93 | 75.6% |

与 [上版固定输入结果](https://github.com/taylor-swift-13/TeSpec/blob/d8fc32e99a912cce67b3cca1c52b53cefbf2d428/regression/qcp-398/results.csv) 比较，398 份输入、执行器、运行库、所有已确认的入口和 394 条 inline 执行轨迹均相同。上版各模式的 PASS、FAIL 全部保持。inline 的 PASS 增加 34 条，另检出 1 条 FAIL。modular 的 PASS 增加 5 条，编号为 28、32、351、352、353。

## 上版已执行、Ensure 未决的 35 条

按 `previous_inline=UNKNOWN` 且 `previous_inline_complete=1` 筛选。逐条比对上版和本轮生成的原始 VC 文件，35 份 SHA-256 全部相同。目标名称、原始文件和证明程序的摘要、实际使用的假设或堆反例见 [统计文件](results.json) 的 `comparison.return_evidence`。分组只用于说明结果，[求值器](../../docs/auto.md#从返回值和终态反推见证)按证明目标和可用观察值选择规则。

| 规约涉及的性质 | 原编号 | inline | modular |
| --- | --- | --- | --- |
| 树和抽象映射 | 28、32、36、39、42、45 | 6 PASS | 2 PASS、4 UNKNOWN |
| 队列 | 231、232 | 2 PASS | 2 UNKNOWN |
| 高阶链表关系和续延 | 350、351、352、353、355、356、363、364、372 | 9 PASS | 3 PASS、6 UNKNOWN |
| 几何记录、栈和状态关系 | 458、459、460、465、466、470、475、476、480、481 | 10 PASS | 10 UNKNOWN |
| 有限下标、最值及数组性质 | 573、578、579、580、581、591、598 | 7 PASS | 7 UNKNOWN |
| 精确堆所有权 | 204 | 1 FAIL | 1 UNKNOWN |

**34 条通过。** 对实际出口的每个未决返回义务，Rocq 均检查了原命题的证明。返回值和写入的内存可用于构造见证，见证仍须同时满足纯条件和空间断言。最优性条件还要证明其他合法选项不会更好。内核检查只覆盖这些返回义务，整次作业可以包含独立的 SMT 判定。

这 35 条的 Auto 阶段单题耗时中位数从 5.63 秒降至 4.35 秒。逐项累计为 257.6 秒和 150.1 秒。统计使用报告中的 `auto_route.wall_seconds`，不含原生执行。并发负载不同，不能据此推算整批加速比。

**1 条反例。** 204 来自 `sac/features/rename.c` 的 `try_rename7`。在本次外部调用模型下，三次 `oracle` 把三个节点的 `data` 写成 1，三个 `next` 仍为 0。实际堆含 24 字节。Ensure 只拥有三个 `data`，共 12 字节，且以 `emp` 结束。原始返回目标的另一分支消去三个 `data` 后，还需从 12 字节的 `next` 推出空堆。两项在精确堆语义下均不成立。SMT 模型的绑定、地址、初始化状态和字节均与实际终态匹配。报告标为 `NOT_CHECKED`，此反例没有 Rocq 证书。

## 两种策略的差异

| inline ＼ modular | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: |
| PASS | 301 | 2 | 85 |
| FAIL | 0 | 2 | 4 |
| UNKNOWN | 0 | 0 | 4 |

inline 通过而 modular 未决的规约从 56 条增至 85 条。原来的 56 条都保持原判，新增的 29 条都来自这批刚通过 inline 的规约。35 条重点规约中，modular 独立证明了 28、32、351、352、353，另有 30 条仍未决，其中包括 inline 找到反例的 204。

| modular 未决原因 | 全集 | 属于上述 35 条 | 本轮 inline 通过 |
| --- | ---: | ---: | ---: |
| 调用或循环边界的堆匹配 | 13 | 3 | 13 |
| 注解变量未绑定 | 13 | 6 | 13 |
| 剩余证明义务 | 36 | 10 | 32 |
| 不变式的覆盖范围 | 5 | 0 | 5 |
| 调用规约的返回类型不支持 | 1 | 0 | 1 |
| 调用权限 | 16 | 11 | 16 |
| 缺少循环不变式 | 2 | 0 | 2 |
| 读取权限 | 3 | 0 | 3 |
| 函数指针契约 | 4 | 0 | 0 |

inline 的 FAIL 为 196、199、203、204、766、926。modular 的 FAIL 为 186、766、926、1030。在一次具体执行中满足 Ensure 的函数，仍可能有不成立的循环不变式或调用边界条件。

## 原先缺少固定 QCP 输入的 33 条

历史列 `previous_fixed_inline` 保留最初 365 份绑定的结果，空白对应后来补齐的 33 份。与上版的同输入比较使用 `previous_inline` 和 `previous_modular`。全部 33 条都向 QCP 提交原函数和原规约。

| 策略 | 确认入口 | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: | ---: |
| inline | 29 | 29 | 0 | 4 |
| modular | 29 | 12 | 0 | 21 |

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
- 并发首轮与复核后判定不同的编号，inline 为 897，modular 为 9、127、897。编号 9 在 modular 首轮触及 SMT 时限，两边都用相同预算单进程复测。与上版一致，127、737、897 在两个模式下都以 30 秒原生时限单进程复核，其他设置不变。逐题表保留并发首轮 `*_primary`、原预算复测 `*_single_worker_6s`、复核标记 `*_retry` 和最后一次配对运行的结果。
- 实测使用 macOS arm64 Release，仓库交付 Linux x86-64 可执行文件。两者对应同一 sac 提交 `58b09a314f3d` 与 SMT 提交 `2cb25d2e32f4`。二进制散列、运行库散列和结果文件散列见 [results.json](results.json) 与 [构建记录](../../bin/tespec-symexec.build.json)。
