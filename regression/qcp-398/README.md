# 398 条 QCP 规约的固定输入回归

[逐题结果](results.csv) · [固定输入](references.json) · [统计和构建摘要](results.json) · [来源清单](../qcp-401/manifest.json)

每个原编号对应一个源文件、目标函数、原规约和一份固定输入。具名规约按原名称选择。224 条来自外部 sac 示例，174 条来自 [QCIP 示例](../../runtime/qcip/QCP_examples/)。原编号 359、360、361 的目标函数只有声明，已从现行清单移除。回归集与 [CN–QCP 主实验](../../benchmark/cn-qcp/README.md)分开统计。

## 本轮固定输入对比

重点复核的 38 条均在上版 inline 通过、modular 留有原始 VC。本轮 **9 条转为 PASS，1 条确认 FAIL，28 条仍未决**。这批规约的未决路径 VC 从 242 个降至 221 个。两种模式都保留全部 398 条，均无 ERROR。

| 策略和轮次 | PASS | FAIL | UNKNOWN | PASS 占比 |
| --- | ---: | ---: | ---: | ---: |
| inline 上版 | 388 | 6 | 4 | 97.5% |
| inline 并发首轮 | 385 | 6 | 7 | 96.7% |
| inline 配对复核后 | 388 | 6 | 4 | 97.5% |
| modular 上版 | 321 | 2 | 75 | 80.7% |
| modular 并发首轮 | 326 | 3 | 69 | 81.9% |
| modular 配对复核后 | 330 | 3 | 65 | 82.9% |

与[上版逐题结果](https://github.com/taylor-swift-13/TeSpec/blob/b91297788a40a679a62b9a36139c920cfb854831/regression/qcp-398/results.csv)相比，全部已有 PASS 保留。398 份输入、运行库、394 份已确认的入口及 inline 轨迹都一致。inline 有 42 条包含外部调用效果。modular 从相同入口独立推演，固定检查调用、断言和不变式，`modular_completed` 仅表示符号推演结束。

## 哪些义务发生了变化

[逐题表](results.csv)按 `previous_inline=PASS`、`previous_modular=UNKNOWN` 和 `previous_modular_reason=residual_vc_requires_proof` 筛选出这 38 条。按原始目标文件摘要去重有 35 份。47–49 和 717–719 逐一相同，统计仍保留各自的来源和编号。

| 本轮判定 | 原编号 | 解决依据 |
| --- | --- | --- |
| PASS | 46 | 从有类型的字段和链接构造树，展开后以构造子等式核对字段 |
| PASS | 320、324、340、342 | 从拼接推长度，保持未用递归资源，连接单元素段，按引理推排列和有序性 |
| PASS | 242、578、583、597 | 常值前缀和、索引界、状态递推及由原假设确定的存在见证 |
| FAIL | 198 | 同一组整数满足所有守卫，并反驳原始断言的每个分支 |

新增 PASS 中，Rocq 核对了 31 个原始目标。第 198 条的否定证明也经内核检查。证据见 [results.json](results.json) 的 `comparison.modular_new_pass_evidence` 和 `comparison.modular_new_refutations`。只有标为 `KERNEL_CHECKED` 的目标获得内核检查。

**第 198 条的两种结论可以同时成立。** 三次外部调用的契约允许各写入一个严格介于 0 与 100 之间的整数。自动构造的 57、99、99 之和为 255，违反严格小于 255 的断言。这是契约允许的反例。inline 在原固定输入和外部效果下执行，默认关闭断言 VC，结果仍为 PASS。

## 剩余义务为什么难

| 逻辑难点 | 原编号 | 剩余路径 VC | 仍需的依据 |
| --- | --- | ---: | --- |
| 符号数组与排序 | 47、48、49、717、718、719、819、820、821、976 | 50 | 交换或写回后，需同时证明任意索引的次序、分段性质与排列关系。 |
| 循环状态与抽象关系 | 573、579、580、589、591、598、612 | 77 | 单步递推还需要窗口、最优性或多层索引等跨步事实。 |
| 几何关系 | 459、466、476、480 | 41 | 同一组点上同时维护排列、顺序及扫描不变式。 |
| 递归堆与分解关系 | 325、326、355、356、372 | 25 | 折叠要求非空依据，分解和合并还要求多个抽象状态共享见证。 |
| 缺少定义 | 187、188 | 28 | 当前冻结环境无法解析所需的递归函数。 |

按每个未决 VC 最后一次检查计，104 个搜索未完成证明，89 个超时，28 个引用无法解析。诊断见 `modular_open_diagnostics`。这些是检查停下来的位置，不能单凭超时判断原命题是否成立。

### 主要瓶颈和代价

**最需要解决的是边界处的抽象状态。** 剩余 221 个 VC 中，循环状态和符号数组两组占 127 个。具体入口能确定本次输入，但循环归纳步要求对满足不变式的任意中间状态成立。尝试更多具体输入不会补出被不变式丢掉的关系。第 325、326 条还暴露出指针非空条件的缺失。仅凭有类型的存储不能在当前模型中推出非空。

| 上版 38 条中的分组 | 上版 Auto 合计秒数 | 本轮 Auto 合计秒数 |
| --- | ---: | ---: |
| 新判定的 10 条 | 247.5 | 152.7 |
| 仍未决的 28 条 | 2962.2 | 3288.6 |
| 全部 38 条 | 3209.6 | 3441.3 |

合计取各作业 `auto_route.wall_seconds` 之和，含并发期间的等待，不是整批运行的墙钟时间。两轮机器负载未固定。新判定组耗时降低 38.3%，整组耗时增加 7.2%。在 38 份原始目标中，只有第 324 条的文件摘要变化，原因是执行器保留了局部断言以外的堆。逐条摘要和耗时见 `comparison.previous_residual_vcs.measurements`。

**优化顺序**应先保留必要的堆和纯约束，按地址和构造子消去可确定的见证，再尝试关系递推。定义和引理只建一次内容索引，使用时仍核对当前作用域。下一步优先限制重复的失败搜索，例如对相同前提下反复出现的子目标共享预算，并把已证明的单步引理按结论复用。没有非空前提、可用定义或必要不变式时，报告具体缺口。不能为获得通过而把这些条件当作事实。

## 可独立重放的核心范围

[准入算法](../../docs/auto.md#自动判定的核心范围)按执行完整性、原始接口、可导入的公式和见证消去后的线性约束划分。`inline_fragment` 和 `modular_fragment` 标注 `finite_linear` 或首个未满足条件。工具先冻结准入结论，再逐条重放，未拿判定筛题。

| 策略 | 纳入作业 | 独立重放的路径 VC | 查询无反例 | 找到候选 | 查询未决 |
| --- | ---: | ---: | ---: | ---: | ---: |
| inline | 103 | 165 | 165 | 0 | 0 |
| modular | 99 | 222 | 222 | 0 | 0 |

两边同时纳入 94 条。纳入作业在本次回归中全部通过，原生执行器也已能处理它们。单元测试另用错误存储值检查反例方向。这一统计衡量可直接决定的范围，不能作为本轮新增通过数，也不保证任意程序或任意时限下都能完成。递归谓词和外部理论仍在完整回归中测试。

## 当前两种策略的差异

| inline ＼ modular | PASS | FAIL | UNKNOWN |
| --- | ---: | ---: | ---: |
| PASS | 330 | 1 | 57 |
| FAIL | 0 | 2 | 4 |
| UNKNOWN | 0 | 0 | 4 |

inline 通过而 modular 未决的数量从 67 降至 57。inline 失败的编号为 196、199、203、204、766、926，modular 失败的编号为 198、766、926。

| modular 未决原因 | 全集 | inline 已通过 | inline 已通过的原编号 |
| --- | ---: | ---: | --- |
| 仍有证明义务 | 32 | 28 | 47、48、49、187、188、325、326、355、356、372、459、466、476、480、573、579、580、589、591、598、612、717、718、719、819、820、821、976 |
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
python3 -m tools.qcp_fragment .spectest/modular/runs/*/report.json
python3 tools/qcp_regression.py --pair .spectest/inline .spectest/modular > .spectest/pair.csv
for mode in inline modular; do
  python3 tools/qcp_regression.py --fixed --execution "$mode" --jobs 1 --verify --id 9 --id 121 --output ".spectest/serial-$mode"
  python3 tools/qcp_regression.py --fixed --execution "$mode" --jobs 1 --verify --min-timeout-seconds 30 --id 127 --id 737 --id 897 --output ".spectest/retry-$mode"
done
```

`--fixed` 读取 [references.json](references.json) 的一个绑定，拒绝自动补值或换规约。省略它会运行输入生成实验。加 `--verify` 核对已发布的逐题判定、入口摘要及 inline 执行轨迹，已知 FAIL 也应精确复现。输出中的 `comparison.json` 还会与历史 [cases.csv](../qcp-401/cases.csv) 比较，历史输入可以不同。`--pair` 要求两次运行的原编号、执行器、清单、固定输入摘要与时限覆盖参数一致。单题证据在 `runs/<编号>/job.json` 和 `report.json` 中。

- 两边使用同一份 [绑定格式](../../docs/usage-reference.md#自动构造具体初态)。88 条显式提供了完整内存单元，其余从已固定的实参、逻辑值和原规约建立堆。入口摘要覆盖这些值、具名规约、目标布局、分支、实际初始堆和补充的依赖。轨迹摘要还覆盖实际执行观察。结果表列出了入口与终态单元数和实际返回值，`null` 表示无返回值，空白表示没有观察到完整执行。未确认入口时不填写摘要。
- inline 关闭边界和断言 VC，modular 固定开启两项。默认循环及调用深度上限各 16，原生时限 6 秒，SMT 2 秒，Rocq 20 秒。186、242、598、1030 的循环上限为 128。242 的全局数组循环和 591 的滑动窗口分别用 180 秒与 60 秒的原生时限。首轮预算都由同一输入表给出。
- 首轮与复核后判定不同的编号，inline 为 127、737、897，modular 为 9、121、127、897。9、121 用相同预算单进程复核，127、737、897 提高到 30 秒原生时限单进程复核。两种策略使用相同的复核清单。逐题表保留首轮结果和实际时限。
- 实测使用 macOS arm64 Release，交付二进制为 Linux x86-64。两者由 sac `b4fe8f2de437` 和 SMT `2cb25d2e32f4` 构建。二进制、运行库和结果文件的摘要见 [results.json](results.json)。
