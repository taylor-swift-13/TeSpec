# abs

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/abs/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 8 个函数配对、57 行输入，去重后有 57 个 QCP 输入。主程序验证结果为 CN [通过](../../results/abs/cn/results.json)，QCP [内核通过](../../results/abs/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. abs

`abs-8d0a6057a813683d` · `source_reviewed`

- CN [cn_original:abs](../../programs/abs/variants/cn_original_abs/cn/abs.c)，[规约声明](../../programs/abs/variants/cn_original_abs/cn/abs.c)，出自 [CN 示例 abs.c](../../../arxiv/fulminate-cn/src/examples/abs.c)
- QCP [qcp_existing:c6e1d6f95af325bd17c0](../../programs/abs/variants/qcp_existing_c6e1d6f95af325bd17c0/qcp/abs.qcp.c)，出自 [QCP 翻译 abs.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/abs.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483647` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_1` | `-7` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_2` | `-1` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_3` | `0` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_4` | `1` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_5` | `7` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_6` | `2147483647` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |

## 2. abs

`abs-384203bfda7fd0e9` · `source_reviewed`

- CN [constructed:case_231246662bd8cebf](../../programs/abs/variants/constructed_case_231246662bd8cebf/cn/cn.c)，[规约声明](../../programs/abs/variants/constructed_case_231246662bd8cebf/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/impl_2/cn.c)
- QCP [constructed:case_231246662bd8cebf](../../programs/abs/variants/constructed_case_231246662bd8cebf/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483647` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_1` | `-7` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_2` | `-1` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_3` | `0` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_4` | `1` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_5` | `7` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_6` | `2147483647` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |

## 3. abs

`abs-bb7fa1e8d04b0dce` · `source_reviewed`

- CN [constructed:case_2a6e78e52e760702](../../programs/abs/variants/constructed_case_2a6e78e52e760702/cn/cn.c)，[规约声明](../../programs/abs/variants/constructed_case_2a6e78e52e760702/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/impl_1/cn.c)
- QCP [constructed:case_2a6e78e52e760702](../../programs/abs/variants/constructed_case_2a6e78e52e760702/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483647` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_1` | `-7` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_2` | `-1` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_3` | `0` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_4` | `1` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_5` | `7` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_6` | `2147483647` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |

## 4. abs · 主变体

`abs-ca152ddc4018b114` · `source_reviewed`

- CN [constructed:case_64495bb50536f9f9](../../programs/abs/variants/constructed_case_64495bb50536f9f9/cn/cn.c)，[规约声明](../../programs/abs/variants/constructed_case_64495bb50536f9f9/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/correct/cn.c)
- QCP [constructed:case_64495bb50536f9f9](../../programs/abs/variants/constructed_case_64495bb50536f9f9/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483647` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_1` | `-7` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_2` | `-1` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_3` | `0` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_4` | `1` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_5` | `7` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_6` | `2147483647` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |

## 5. abs

`abs-cfd444df47a3f479` · `source_reviewed`

- CN [constructed:case_64bc0d58cbb360cd](../../programs/abs/variants/constructed_case_64bc0d58cbb360cd/cn/cn.c)，[规约声明](../../programs/abs/variants/constructed_case_64bc0d58cbb360cd/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/spec_2/cn.c)
- QCP [constructed:case_64bc0d58cbb360cd](../../programs/abs/variants/constructed_case_64bc0d58cbb360cd/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483647` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_1` | `-7` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_2` | `-1` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_3` | `0` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_4` | `1` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_5` | `7` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_6` | `2147483647` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |

## 6. abs

`abs-13efe9dc0d979637` · `source_reviewed`

- CN [constructed:case_90ccad4b1077da1b](../../programs/abs/variants/constructed_case_90ccad4b1077da1b/cn/cn.c)，[规约声明](../../programs/abs/variants/constructed_case_90ccad4b1077da1b/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/spec_1/cn.c)
- QCP [constructed:case_90ccad4b1077da1b](../../programs/abs/variants/constructed_case_90ccad4b1077da1b/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483647` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_1` | `-7` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_2` | `-1` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_3` | `0` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_4` | `1` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_5` | `7` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_6` | `2147483647` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |

## 7. abs

`abs-1b54c63cb5a664d2` · `source_reviewed`

- CN [constructed:case_a1dfee652c7b9649](../../programs/abs/variants/constructed_case_a1dfee652c7b9649/cn/cn.c)，[规约声明](../../programs/abs/variants/constructed_case_a1dfee652c7b9649/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/spec_3/cn.c)
- QCP [constructed:case_a1dfee652c7b9649](../../programs/abs/variants/constructed_case_a1dfee652c7b9649/qcp/qcp.c)，出自 [配对变体 qcp.c（有修改）](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | FAIL / CRASH / CRASH | [PASS](../../results/abs/fulminate/results.json) | [CRASH](../../results/abs/tespec/current-executions.json) | [CRASH](../../results/abs/tespec/current-executions.json) |
| `value_1` | `-2147483647` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_2` | `-7` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_3` | `-1` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_4` | `0` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_5` | `1` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_6` | `7` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_7` | `2147483647` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |

## 8. abs

`abs-80ecf61e68d8967c` · `source_reviewed`

- CN [constructed:case_d36d895752e7a406](../../programs/abs/variants/constructed_case_d36d895752e7a406/cn/cn.c)，[规约声明](../../programs/abs/variants/constructed_case_d36d895752e7a406/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/impl_3/cn.c)
- QCP [constructed:case_d36d895752e7a406](../../programs/abs/variants/constructed_case_d36d895752e7a406/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/abs/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483647` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_1` | `-7` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_2` | `-1` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_3` | `0` | PASS | [PASS](../../results/abs/fulminate/results.json) | [PASS](../../results/abs/tespec/current-executions.json) | [PASS](../../results/abs/tespec/current-executions.json) |
| `value_4` | `1` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_5` | `7` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
| `value_6` | `2147483647` | FAIL | [FAIL](../../results/abs/fulminate/results.json) | [FAIL](../../results/abs/tespec/current-executions.json) | [FAIL](../../results/abs/tespec/current-executions.json) |
