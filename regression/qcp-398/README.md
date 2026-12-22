# 398 条 QCP 规约的固定输入回归

[逐题结果](results.csv) · [固定输入](references.json) · [统计和构建摘要](results.json) · [来源清单](../qcp-401/manifest.json)

每个原编号对应一个源文件、目标函数、原规约和一份固定输入。具名规约按原名称选择。224 条来自外部 sac 示例，174 条来自 [QCIP 示例](../../runtime/qcip/QCP_examples/)。原编号 359、360、361 的目标函数只有声明，已从现行清单移除。回归集与 [CN–QCP 主实验](../../benchmark/cn-qcp/README.md)分开统计。

## 同一份输入的两种执行策略

两个模式各提交 398 个 QCP 作业，均无自动补值。394 条两边确认的入口摘要一致，4 条两边都没有确认入口。所有作业均生成报告，没有 ERROR。inline 完成 394 次具体执行，其中 42 次包含执行器记录的外部调用效果。modular 只确认初始堆，随后生成调用和循环等证明义务，不产生具体返回值或终态内存。

| 策略与输入 | PASS | FAIL | UNKNOWN | PASS 占比 |
| --- | ---: | ---: | ---: | ---: |
| inline 上版自动输入 | 340 | 5 | 53 | 85.4% |
| inline 固定输入并发首轮 | 351 | 5 | 42 | 88.2% |
| inline 固定输入复核后 | 354 | 5 | 39 | 88.9% |
| modular 上版自动输入 | 293 | 4 | 101 | 73.6% |
| modular 固定输入并发首轮 | 294 | 4 | 100 | 73.9% |
| modular 固定输入复核后 | 296 | 4 | 98 | 74.4% |

上版为 TeSpec 提交 `bd854b9047` 的同一批 398 条。输入与执行器版本均有变化，不能把差额全部归因于求解算法。上版另外保存了 365 条固定输入的 inline 结果，344 PASS、5 FAIL、16 UNKNOWN。本轮原样复用这 365 份绑定。复核后的判定、入口摘要和执行轨迹均与上版一致。此前 inline 通过而 modular 未决的 51 条，本轮按同一口径统计为 56 条。两种模式都保留了上版全部 PASS 和 FAIL。此前未决而本次通过的条数分别为 14 和 3。

| inline ＼ modular | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: |
| PASS | 296 | 2 | 56 |
| FAIL | 0 | 2 | 3 |
| UNKNOWN | 0 | 0 | 39 |

inline 的 39 条 UNKNOWN 中，35 条已经得到终态，仍有返回证明义务，另外 4 条没有确认入口。modular 的 98 条 UNKNOWN 按执行器给出的首要原因分类如下。

| modular 未决原因 | 全集 | 原来缺少输入的 33 条 |
| --- | ---: | ---: |
| 剩余证明义务 | 41 | 10 |
| 调用权限 | 16 | 7 |
| 注解变量未绑定 | 13 | 3 |
| 调用或循环边界的堆匹配 | 13 | 2 |
| 不变式的覆盖范围 | 5 | 0 |
| 函数指针契约 | 4 | 4 |
| 读取权限 | 3 | 0 |
| 缺少循环不变式 | 2 | 0 |
| 调用规约的返回类型不支持 | 1 | 0 |

inline 的 FAIL 为 196、199、203、766、926。modular 的 FAIL 为 186、766、926、1030。实际返回值满足给定测试的 Ensure 时，循环不变式仍可能有反例，因此同一行的两种结论可以不同。

## 上版缺少 QCP 输入的 33 条

现在为这 33 条分别向 QCP 提交原函数与原规约，已移除独立的宿主机 C 测试。可在结果表中筛选 `previous_fixed_inline` 为空的行。每项手写输入只涉及绑定、内存、外部依赖或运行预算。

| 策略 | 确认入口 | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: | ---: |
| inline | 29 | 10 | 0 | 23 |
| modular | 29 | 7 | 0 | 26 |

- inline 通过 121、209、210、242、290、362、388、596、1047、1048。modular 通过 121、209、210、362、388、1047、1048。
- 28、32、36、39、42、45 以空映射和空树绑定树谓词。350–353、355、356、363、364、372、459、466、476 将续延或后置关系写成有类型的函数项。关系描述从给定初始状态可达的返回值与终态。598 使用一段划分的输入。以上 19 条均已完成 inline 执行，原始返回义务仍未解决。
- 1035、1049、1050、1077 的 `Require` 依赖函数指针契约。前三条使用未提供定义的抽象谓词，1077 需要嵌套函数规约。给定地址只能固定指针值，当前没有把具体回调与这些契约关联起来的证据。两种模式均报告 `unresolved_function_pointer_spec`，不计为进入函数体。
- 121、362–364、1047、1048 在 `externals` 中补充了原文件只声明的被调函数。121 用三个非空节点，362 用三节点链表。363、364 用空表。合并、长度、插入排序和外部标记函数的语句都随输入保存。原目标、原先决条件、后置条件和依赖声明的规约均保留。结果限于给出的依赖和输入，不证明这些依赖的所有调用。

## 重放和复核

在 TeSpec 根目录执行。默认读取 `../sac_c_parser/examples`、`bin/tespec-symexec` 和 `runtime/qcip`。可以用 `--examples`、`--binary`、`--runtime` 指定等价的本机构建。输出目录必须不存在。

```sh
python3 tools/qcp_regression.py --fixed --check
python3 tools/qcp_regression.py --fixed --execution inline --id 121 --verify --output .spectest/one
python3 tools/qcp_regression.py --fixed --execution inline --jobs 5 --output .spectest/inline
python3 tools/qcp_regression.py --fixed --execution modular --jobs 7 --output .spectest/modular
python3 tools/qcp_regression.py --pair .spectest/inline .spectest/modular > .spectest/pair.csv
for mode in inline modular; do
  python3 tools/qcp_regression.py --fixed --execution "$mode" --jobs 1 --verify --min-timeout-seconds 30 --id 127 --id 737 --id 897 --output ".spectest/retry-$mode"
done
```

`--fixed` 读取 [references.json](references.json) 的一个绑定，拒绝自动补值或换规约。省略它会运行输入生成实验。加 `--verify` 核对已发布的逐题判定、入口摘要及 inline 执行轨迹，已知 FAIL 也应精确复现。输出中的 `comparison.json` 还会与历史 [cases.csv](../qcp-401/cases.csv) 比较，历史输入可以不同。`--pair` 要求两次运行的原编号、执行器、清单、固定输入摘要与时限覆盖参数一致。单题证据在 `runs/<编号>/job.json` 和 `report.json` 中。

- 两边使用同一份 [绑定格式](../../docs/usage-reference.md#自动构造具体初态)。88 条显式提供了完整内存单元，其余从已固定的实参、逻辑值和原规约建立堆。入口摘要覆盖这些值、具名规约、目标布局、分支、实际初始堆和补充的依赖。轨迹摘要还覆盖实际执行观察。结果表列出了入口与终态单元数和实际返回值，`null` 表示无返回值，空白表示没有观察到完整执行。未确认入口时不填写摘要。
- inline 关闭边界和断言 VC，modular 固定开启两项。默认循环及调用深度上限各 16，原生时限 6 秒，SMT 2 秒，Rocq 20 秒。186、242、598、1030 的循环上限为 128。242 的全局数组循环和 591 的滑动窗口分别用 180 秒与 60 秒的原生时限。首轮预算都由同一输入表给出。
- 并发首轮有 5 次在回放入口堆时碰到 6 秒时限。先用原时限单进程复测 inline 的 127、737、897 和 modular 的 127、897。为保持配对，这三条在两个模式下又统一用 `--min-timeout-seconds 30 --jobs 1` 复核，绑定和其余设置不变。结果表保留首轮 `*_primary`、同预算复测 `*_single_worker_6s` 和复核标记 `*_retry`。最终判定采用两边最后一次配对运行。两边都是 UNKNOWN 时仍分别记录失败阶段和未解 VC 类型。
- 实测使用 macOS arm64 Release，仓库交付 Linux x86-64 可执行文件。两者对应同一 sac 提交 `58b09a314f3d` 与 SMT 提交 `2cb25d2e32f4`。二进制散列、运行库散列和结果文件散列见 [results.json](results.json) 与 [构建记录](../../bin/tespec-symexec.build.json)。
