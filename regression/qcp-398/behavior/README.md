# 用独立要求测试 QCP 规约

[逐条对比](comparison.csv) · [通用性质和未决原因](behavior.csv) · [独立要求及出处](requirements.json) · [逐次查询、绑定及见证](evidence.jsonl) · [受控替换](controls.csv) · [检查语义](../../../docs/contract-testing.md#按调用者的要求检查规约)

2026-12-28。以 [8e6bd7c796](https://github.com/taylor-swift-13/TeSpec/tree/8e6bd7c796ff2100003eee4eeaa2fc3ad7a5ab18/regression/qcp-398/cardinality) 为基线。沿用[原编号与参考输入](../README.md)，其中 sac 示例 224 条，QCIP 示例 174 条。前端提取声明，Auto 在符号字节图上检查。全程不调用 C 函数体、外部函数或 ITP，不读取以往执行的返回值和终态。通用扫描不提供绑定。题意测试另外提供任务描述中的输入或输入族。

## 一条总且唯一的规约漏掉了合法输入

第 598 条的[题面](../../../runtime/qcip/QCP_examples/LLM_bench/Algorithms/split_array_largest_sum/problem.txt#L6-L15)要求将数组切成若干非空连续段，使最大段和最小。只分一段时答案就是数组之和。[原始声明](../../../runtime/qcip/QCP_examples/LLM_bench/Algorithms/split_array_largest_sum/split_array_largest_sum.c#L63-L80)在 Require 中额外要求最优值至多为十亿。它通过了存在性、唯一性和共同出口检查，因为三个问题都只考察 Require 已接受的输入。

固定段数为 1，数组前十项均为 99,999,999。下表只改变最后一项。

| 末项 | 正确答案 | 入口 | 所有答案正确 | 存在正确答案 |
| ---: | ---: | --- | --- | --- |
| 9 | 999,999,999 | 接受 | 是 | 是 |
| 10 | 1,000,000,000 | [接受](cutoff/accepted.smt2) | 是 | 是 |
| 11 | 1,000,000,001 | [拒绝](cutoff/excluded.smt2) | 不适用 | 不适用 |

三个数组都符合题面的元素范围，答案均可用有符号 32 位整数表示。输入族只给定长度和元素范围、单段约束、模型地址、求和目标和返回类型的可表示范围。求解器自动找到长度、元素和临界答案。把最后一项从 10 改成 11 后，入口公式中同一个存在变量须等于 1,000,000,001 且不超过 1,000,000,000。

[DomainReview.v](../../../paper/theory/DomainReview.v) 直接导入 QCIP 的[分段定义](../../../runtime/qcip/SeparationLogic/examples/LLM_bench/Algorithms/split_array_largest_sum/split_array_largest_sum_lib.v#L40-L64)。`domain_gap` 证明该输入在任意存储表示下都无法满足入口。`short_inputs` 证明只要数组资源成立，长度至多 10 的题面输入对任意合法段数都不会被该上界拒绝。因此 11 是触发这项限制的最短长度。

这是**新增的一项输入域缺陷**。修订时需区分题面允许的数学结果和接口的可表示范围。仅删除十亿上界仍会遇到正确答案超过 `INT_MAX` 的输入。可以把正常返回域明确到结果可表示的范围，也可以扩大返回类型并同步修订规约。此次保留全部被测声明原文。

## 语义检查如何判定

给定外部要求，检查必须出现的事件是否都可实现，以及规约承认的事件是否都被允许。事件可以是入口、带返回和终态的转移，或两次调用的观察。若真实事件集在 L 和 U 之间，L 中的禁止事件与 U 中缺失的必需事件都能反驳要求。递归未展开区域阻碍排除时保留 UNKNOWN。[BehavioralTests.v](../../../paper/theory/BehavioralTests.v) 证明这两种判定及有限覆盖条件。

- `entry` 要求至少存在一个符合选择条件的合法入口。固定输入时需明确哪些坐标来自题面。选择域太宽可能掩盖遗漏。
- `all` 排除所有禁止的出口。反例固定所选路径及其模型，再单独检查一次。配对查询将第二份转移的实参、初态、逻辑变量和出口全部改名。
- `some` 对每个选中的逻辑入口检查至少一个符合要求的出口。报告缺失时固定入口，重新开放所有出口坐标并检查全部分支。两份逻辑绑定分别允许同一个返回值，仍可能要求互不相容的终态。物理输入的共同出口另用 `realizable` 检查。

[搜索器](../../../spectest/contract_probes.py)从 Require 提取十进制整数，把正负值、零及相邻整数作为候选目标。用户给出一组标量与等长整数向量、取值范围、关于参数和向量和的仿射评分，以及独立的观察条件。按长度递增求解目标等式，同一长度按字典序取最大向量。默认最多 32 个元素，允许显式调整至 128。搜索未覆盖的输入不产生通过结论。求解器和驱动不根据题号、函数名或算法名称选策略。

## 结果分层

**有明确题面依据的检查。** [要求文件](requirements.json)包含五道题、九条声明，共 46 组输入。每组做三个检查。45 组入口合法，全部允许正确答案，其中 21 组强制正确答案。另 24 组也允许错误答案，来自字典大小写和水井两道题的六条声明，复现了[此前的发现](../review/README.md)。唯一被拒绝的是第 598 条的上述输入。对应两个出口检查均为 `INVALID_INPUT`。138 次查询无 UNKNOWN。未发现原始声明在已接受的输入上强制返回唯一错误答案的新证据。

**需要确认的假设。** 第 578、591 条的单元素输入超过 10,000 时被拒绝。随库题面没有写明数值上限。两组各有四个被拒绝的测试点，尚需确认接口范围。第 580 条输入 [1, 2] 时长度必须为 2，但允许工作区偏离题面描述的最小尾值。调用者能否依赖该工作区取决于接口约定。这三项均未计入确认缺陷。

**无绑定的通用筛查。** 把地址集合不变、完整字节图不变、相同实参得到相同返回值作为待检验的要求。第三项只应用于非 void 声明，初始存储可不同。三个问题分别覆盖资源、内容和跨调用依赖。下表的反例只反驳对应假设。

| 问题 | 查询 | 成立 | 反例 | UNKNOWN |
| --- | ---: | ---: | ---: | ---: |
| 保持地址集合 | 398 | 177 | 66 | 155 |
| 保持全部字节 | 398 | 154 | 118 | 126 |
| 实参决定返回值 | 291 | 70 | 118 | 103 |
| 合计 | 1,087 | 401 | 302 | 384 |

共 197 条声明至少反驳一个假设，其中 56 条有唯一且总的出口。后者改变持有地址集合的两个例子是释放函数 114、331。它们说明仅凭这些假设无法判断题意。384 次未决中有 225 次尚未完整翻译转移关系，64 次涉及不支持的逻辑绑定类型，26 次求解未决定。时间预算可能使临界查询在重跑时变化。

**受控实验。** 从[可独立解析的标量子集](../review/scalar.csv)选取全部 26 条总且唯一的整数声明，含九种不同文本的观察公式。用原始后件作为参照，改变一个合法元组的答案，翻转最低位。对照版在同一点写回原答案。脚本核对完整关系，检查作业没有得到修改点。78 份声明均通过 `function`。`all` 和 `some` 各自找回全部 26 个修改点，原版和等价对照均无误报。重放 884 个 SMT 查询。此实验衡量给定要求时的检出能力，人工修改单列。

## 和前版逐题比较

| 问题 | 无绑定 成立 / 反例 / 未决 | 固定输入 成立 / 反例 / 未决 |
| --- | --- | --- |
| 至少一个出口 | 373 / 16 / 9 | 386 / 0 / 12 |
| 至多一个出口 | 191 / 163 / 44 | 242 / 105 / 51 |
| 恰好一个出口 | 190 / 166 / 42 | 241 / 105 / 52 |
| 同一可见初态有共同出口 | 373 / 16 / 9 | 386 / 0 / 12 |

两轮 3,184 项判定逐条相同。单独搜索任一合法转移时，固定输入从 325 条有解、73 条未决变为 327 条有解、71 条未决。578、583 现在能通过有限关系归约直接找到出口。两轮无绑定及固定输入的多出口见证数仍为 163 和 105。

实测环境为 macOS Arm64、三个工作进程，每次 SMT 查询默认两秒。声明基础批次用时 12.01 秒，存在性与唯一性主计算 15.89 秒，共同出口主计算 11.32 秒。后两项不含重放。语义扫描共 1,261 次，含 1,353 次 SMT 复核，用时 37.53 秒。没有把另行运行的受控替换计入这段时间。

## 复现

从 TeSpec 根目录运行。输出目录需要是新目录，默认使用同级 sac 示例和仓库中的执行器。其他平台可以给首条命令加 `--binary`、`--runtime` 和 `--examples` 指向同版本构建。最后一项需要与本机 Rocq 匹配的已编译 QCIP 库。

```sh
D=.spectest/behavior
B=regression/qcp-398
python3 tools/contract_regression.py --declarations-only "$D/base" --jobs 3
python3 tools/contract_cardinality.py "$D/base" "$D/count" --jobs 3
python3 tools/contract_realizability.py "$D/base" "$D/count" "$D/common" --jobs 3
python3 tools/compare_contract_runs.py "$B/cardinality" "$D/count" "$D/common" "$D/comparison.csv" --expected-count 398
python3 tools/contract_behavior.py "$D/base" "$D/scan" --jobs 3 --requirements "$B/behavior/requirements.json"
python3 tools/contract_law_controls.py "$D/base" "$D/controls"
python3 paper/scripts/audit-behavior.py --base "$D/base"
bash paper/scripts/check-decision-core.sh "$D/base"
bash paper/scripts/check-domain-review.sh /path/to/compiled/qcip
```

`behavior.csv` 保留声明导出的 SHA-256，`evidence.jsonl` 每行记录一个查询。`basis` 区分待检验假设、题面要求和条件假设。`replay` 记录重新求解的结论。完整 SMT 文件随运行生成，另保留 598 的[导出](cutoff/frontend.json)和两个相邻入口公式。Rocq 检查语义定理和独立复核，未验证整个 Python 翻译器或逐条重建 SMT 证明。
