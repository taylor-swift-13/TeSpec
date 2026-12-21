# add

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/add/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 10 个函数配对、122 行输入，去重后有 110 个 QCP 输入。主程序验证结果为 CN [通过](../../results/add/cn/results.json)，QCP [内核通过](../../results/add/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. add

`add-7bb8f0f6713e891e` · `source_reviewed`

- CN [cn_original:add_2](../../programs/add/variants/cn_original_add_2/cn/add_2.c)，[规约声明](../../programs/add/variants/cn_original_add_2/cn/add_2.c)，出自 [CN 示例 add_2.c](../../../arxiv/fulminate-cn/src/examples/add_2.c)
- QCP [qcp_existing:3b1053f610fb86c8ce7b](../../programs/add/variants/qcp_existing_3b1053f610fb86c8ce7b/qcp/add_2.qcp.c)，出自 [QCP 翻译 add_2.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/add_2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_1` | `{"x":1,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_2` | `{"x":0,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_3` | `{"x":1,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_4` | `{"x":-1,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_5` | `{"x":2,"y":2}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_6` | `{"x":7,"y":-3}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_7` | `{"x":-7,"y":3}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_8` | `{"x":2147483647,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_9` | `{"x":-2147483648,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_10` | `{"x":2147483646,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_11` | `{"x":-2147483647,"y":-1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |

## 2. add · 主变体

`add-58d5a63c6f41f509` · `source_reviewed`

- CN [constructed:case_1fcd3b942b19992d](../../programs/add/variants/constructed_case_1fcd3b942b19992d/cn/cn.c)，[规约声明](../../programs/add/variants/constructed_case_1fcd3b942b19992d/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/correct/cn.c)
- QCP [constructed:case_1fcd3b942b19992d](../../programs/add/variants/constructed_case_1fcd3b942b19992d/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_1` | `{"x":1,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_2` | `{"x":0,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_3` | `{"x":1,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_4` | `{"x":-1,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_5` | `{"x":2,"y":2}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_6` | `{"x":7,"y":-3}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_7` | `{"x":-7,"y":3}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_8` | `{"x":2147483647,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_9` | `{"x":-2147483648,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_10` | `{"x":2147483646,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_11` | `{"x":-2147483647,"y":-1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |

## 3. add

`add-7b6350964761563c` · `source_reviewed`

- CN [cn_original:add_1](../../programs/add/variants/cn_original_add_1/cn/add_1.c)，[规约声明](../../programs/add/variants/cn_original_add_1/cn/add_1.c)，出自 [CN 示例 add_1.c](../../../arxiv/fulminate-cn/src/examples/add_1.c)
- QCP [qcp_existing:3b1053f610fb86c8ce7b](../../programs/add/variants/qcp_existing_3b1053f610fb86c8ce7b/qcp/add_2.qcp.c)，出自 [QCP 翻译 add_2.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/add_2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_1` | `{"x":1,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_2` | `{"x":0,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_3` | `{"x":1,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_4` | `{"x":-1,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_5` | `{"x":2,"y":2}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_6` | `{"x":7,"y":-3}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_7` | `{"x":-7,"y":3}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_8` | `{"x":2147483647,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_9` | `{"x":-2147483648,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_10` | `{"x":2147483646,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_11` | `{"x":-2147483647,"y":-1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |

## 4. add

`add-c05eca6603d58ca8` · `source_reviewed`

- CN [constructed:case_5983d3e87cbcfbb0](../../programs/add/variants/constructed_case_5983d3e87cbcfbb0/cn/cn.c)，[规约声明](../../programs/add/variants/constructed_case_5983d3e87cbcfbb0/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/spec_2/cn.c)
- QCP [constructed:case_5983d3e87cbcfbb0](../../programs/add/variants/constructed_case_5983d3e87cbcfbb0/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_1` | `{"x":1,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_2` | `{"x":0,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_3` | `{"x":1,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_4` | `{"x":-1,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_5` | `{"x":2,"y":2}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_6` | `{"x":7,"y":-3}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_7` | `{"x":-7,"y":3}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_8` | `{"x":2147483647,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_9` | `{"x":-2147483648,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_10` | `{"x":2147483646,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_11` | `{"x":-2147483647,"y":-1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |

## 5. add

`add-26f8de7b5b5258c6` · `source_reviewed`

- CN [constructed:case_02b2381d096663a1](../../programs/add/variants/constructed_case_02b2381d096663a1/cn/cn.c)，[规约声明](../../programs/add/variants/constructed_case_02b2381d096663a1/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/spec_1/cn.c)
- QCP [constructed:case_02b2381d096663a1](../../programs/add/variants/constructed_case_02b2381d096663a1/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_1` | `{"x":1,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_2` | `{"x":0,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_3` | `{"x":1,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_4` | `{"x":-1,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_5` | `{"x":2,"y":2}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_6` | `{"x":7,"y":-3}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_7` | `{"x":-7,"y":3}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_8` | `{"x":2147483647,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_9` | `{"x":-2147483648,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_10` | `{"x":2147483646,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_11` | `{"x":-2147483647,"y":-1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |

## 6. add

`add-6d1d8fdfa078920b` · `source_reviewed`

- CN [constructed:case_e9ab4f423c181baa](../../programs/add/variants/constructed_case_e9ab4f423c181baa/cn/cn.c)，[规约声明](../../programs/add/variants/constructed_case_e9ab4f423c181baa/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/impl_1/cn.c)
- QCP [constructed:case_e9ab4f423c181baa](../../programs/add/variants/constructed_case_e9ab4f423c181baa/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_1` | `{"x":1,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_2` | `{"x":0,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_3` | `{"x":1,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_4` | `{"x":-1,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_5` | `{"x":2,"y":2}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_6` | `{"x":7,"y":-3}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_7` | `{"x":-7,"y":3}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_8` | `{"x":2147483647,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_9` | `{"x":-2147483648,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_10` | `{"x":2147483646,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_11` | `{"x":-2147483647,"y":-1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |

## 7. add

`add-078757f7e77c81aa` · `source_reviewed`

- CN [constructed:case_58ec07756ca9f798](../../programs/add/variants/constructed_case_58ec07756ca9f798/cn/cn.c)，[规约声明](../../programs/add/variants/constructed_case_58ec07756ca9f798/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/spec_3/cn.c)
- QCP [constructed:case_58ec07756ca9f798](../../programs/add/variants/constructed_case_58ec07756ca9f798/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_1` | `{"x":1,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_2` | `{"x":0,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_3` | `{"x":1,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_4` | `{"x":-1,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_5` | `{"x":2,"y":2}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_6` | `{"x":7,"y":-3}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_7` | `{"x":-7,"y":3}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_8` | `{"x":2147483647,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_9` | `{"x":-2147483648,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_10` | `{"x":2147483646,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_11` | `{"x":-2147483647,"y":-1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_12` | `{"x":2147483647,"y":1}` | FAIL / CRASH / CRASH | [PASS](../../results/add/fulminate/results.json) | [CRASH](../../results/add/tespec/current-executions.json) | [CRASH](../../results/add/tespec/current-executions.json) |
| `pair_13` | `{"x":-2147483648,"y":-1}` | FAIL / CRASH / CRASH | [PASS](../../results/add/fulminate/results.json) | [CRASH](../../results/add/tespec/current-executions.json) | [CRASH](../../results/add/tespec/current-executions.json) |

## 8. add

`add-c6a2f1a08948490f` · `source_reviewed`

- CN [constructed:case_07d0fb1ee3d160de](../../programs/add/variants/constructed_case_07d0fb1ee3d160de/cn/cn.c)，[规约声明](../../programs/add/variants/constructed_case_07d0fb1ee3d160de/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/impl_2/cn.c)
- QCP [constructed:case_07d0fb1ee3d160de](../../programs/add/variants/constructed_case_07d0fb1ee3d160de/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_1` | `{"x":1,"y":0}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_2` | `{"x":0,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_3` | `{"x":1,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_4` | `{"x":-1,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_5` | `{"x":2,"y":2}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_6` | `{"x":7,"y":-3}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_7` | `{"x":-7,"y":3}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_8` | `{"x":2147483647,"y":0}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_9` | `{"x":-2147483648,"y":0}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_10` | `{"x":2147483646,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_11` | `{"x":-2147483647,"y":-1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |

## 9. add

`add-1ab68c82bacf9dfd` · `source_reviewed`

- CN [constructed:case_091faf96cae5ed4b](../../programs/add/variants/constructed_case_091faf96cae5ed4b/cn/cn.c)，[规约声明](../../programs/add/variants/constructed_case_091faf96cae5ed4b/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/impl_3/cn.c)
- QCP [constructed:case_091faf96cae5ed4b](../../programs/add/variants/constructed_case_091faf96cae5ed4b/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/add_0/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_1` | `{"x":1,"y":0}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_2` | `{"x":0,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_3` | `{"x":1,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_4` | `{"x":-1,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_5` | `{"x":2,"y":2}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_6` | `{"x":7,"y":-3}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_7` | `{"x":-7,"y":3}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_8` | `{"x":2147483647,"y":0}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_9` | `{"x":-2147483648,"y":0}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_10` | `{"x":2147483646,"y":1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |
| `pair_11` | `{"x":-2147483647,"y":-1}` | FAIL | [FAIL](../../results/add/fulminate/results.json) | [FAIL](../../results/add/tespec/current-executions.json) | [FAIL](../../results/add/tespec/current-executions.json) |

## 10. add

`add-254dc002e032d2d0` · `source_reviewed`

- CN [cn_original:add_0](../../programs/add/variants/cn_original_add_0/cn/add_0.c)，[规约声明](../../programs/add/variants/cn_original_add_0/cn/add_0.c)，出自 [CN 示例 add_0.c](../../../arxiv/fulminate-cn/src/examples/add_0.c)
- QCP [qcp_existing:6d10836cad8b10cca071](../../programs/add/variants/qcp_existing_6d10836cad8b10cca071/qcp/add_0.qcp.c)，出自 [QCP 翻译 add_0.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/add_0.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `pair_0` | `{"x":0,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_1` | `{"x":1,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_2` | `{"x":0,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_3` | `{"x":1,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_4` | `{"x":-1,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_5` | `{"x":2,"y":2}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_6` | `{"x":7,"y":-3}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_7` | `{"x":-7,"y":3}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_8` | `{"x":2147483647,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_9` | `{"x":-2147483648,"y":0}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_10` | `{"x":2147483646,"y":1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
| `pair_11` | `{"x":-2147483647,"y":-1}` | PASS | [PASS](../../results/add/fulminate/results.json) | [PASS](../../results/add/tespec/current-executions.json) | [PASS](../../results/add/tespec/current-executions.json) |
