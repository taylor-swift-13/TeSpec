# read

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/read/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 10 个函数配对、61 行输入，去重后有 61 个 QCP 输入。主程序验证结果为 CN [通过](../../results/read/cn/results.json)，QCP [内核通过](../../results/read/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. read

`read-d1fba7810a3cf22d` · `source_reviewed`

- CN [cn_original:read2](../../programs/read/variants/cn_original_read2/cn/read2.c)，[规约声明](../../programs/read/variants/cn_original_read2/cn/read2.c)，出自 [CN 示例 read2.c](../../../arxiv/fulminate-cn/src/examples/read2.c)
- QCP [qcp_existing:12b7b9308ca320855b72](../../programs/read/variants/qcp_existing_12b7b9308ca320855b72/qcp/read2.qcp.c)，出自 [QCP 翻译 read2.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/read2.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_1` | `-1` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_3` | `1` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_4` | `7` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_5` | `2147483647` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |

## 2. read

`read-0737028343276197` · `source_reviewed`

- CN [cn_original:read](../../programs/read/variants/cn_original_read/cn/read.c)，[规约声明](../../programs/read/variants/cn_original_read/cn/read.c)，出自 [CN 示例 read.c](../../../arxiv/fulminate-cn/src/examples/read.c)
- QCP [qcp_existing:da492a72f5083bc517fc](../../programs/read/variants/qcp_existing_da492a72f5083bc517fc/qcp/read.qcp.c)，出自 [QCP 翻译 read.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/read.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_1` | `-1` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_3` | `1` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_4` | `7` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_5` | `2147483647` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |

## 3. read · 主变体

`read-61054d2ac37c0dca` · `source_reviewed`

- CN [constructed:case_6d90d7cd08323aa9](../../programs/read/variants/constructed_case_6d90d7cd08323aa9/cn/cn.c)，[规约声明](../../programs/read/variants/constructed_case_6d90d7cd08323aa9/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/correct/cn.c)
- QCP [constructed:case_6d90d7cd08323aa9](../../programs/read/variants/constructed_case_6d90d7cd08323aa9/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_1` | `-1` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_3` | `1` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_4` | `7` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_5` | `2147483647` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |

## 4. read

`read-59b68d2333ac86dc` · `source_reviewed`

- CN [cn_original:read.broken](../../programs/read/variants/cn_original_read.broken/cn/read.broken.c)，[规约声明](../../programs/read/variants/cn_original_read.broken/cn/read.broken.c)，出自 [CN 示例 read.broken.c](../../../arxiv/fulminate-cn/src/examples/read.broken.c)
- QCP [qcp_existing:5f0745ae2e1e60380a4b](../../programs/read/variants/qcp_existing_5f0745ae2e1e60380a4b/qcp/read_missing_post.qcp.c)，出自 [QCP 翻译 read_missing_post.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/read_missing_post/read_missing_post.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_2` | `0` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_3` | `1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_4` | `7` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_5` | `2147483647` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |

## 5. read

`read-304f13ba0e339c21` · `source_reviewed`

- CN [constructed:case_0c4f0994b9906bcc](../../programs/read/variants/constructed_case_0c4f0994b9906bcc/cn/cn.c)，[规约声明](../../programs/read/variants/constructed_case_0c4f0994b9906bcc/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/spec_3/cn.c)
- QCP [constructed:case_0c4f0994b9906bcc](../../programs/read/variants/constructed_case_0c4f0994b9906bcc/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_2` | `0` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_3` | `1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_4` | `7` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_5` | `2147483647` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |

## 6. read

`read-8feede7e820b6be5` · `source_reviewed`

- CN [constructed:case_ad51dbc30c6260f6](../../programs/read/variants/constructed_case_ad51dbc30c6260f6/cn/cn.c)，[规约声明](../../programs/read/variants/constructed_case_ad51dbc30c6260f6/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/spec_1/cn.c)
- QCP [constructed:case_ad51dbc30c6260f6](../../programs/read/variants/constructed_case_ad51dbc30c6260f6/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_3` | `1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_4` | `7` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_5` | `2147483647` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |

## 7. read

`read-efe44276015f7ad8` · `source_reviewed`

- CN [constructed:case_c5b611b7525792d3](../../programs/read/variants/constructed_case_c5b611b7525792d3/cn/cn.c)，[规约声明](../../programs/read/variants/constructed_case_c5b611b7525792d3/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/impl_3/cn.c)
- QCP [constructed:case_c5b611b7525792d3](../../programs/read/variants/constructed_case_c5b611b7525792d3/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_3` | `1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_4` | `7` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_5` | `2147483647` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |

## 8. read

`read-25f9162adb8f32bf` · `source_reviewed`

- CN [constructed:case_2ca8ba1f4ef270af](../../programs/read/variants/constructed_case_2ca8ba1f4ef270af/cn/cn.c)，[规约声明](../../programs/read/variants/constructed_case_2ca8ba1f4ef270af/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/spec_2/cn.c)
- QCP [constructed:case_2ca8ba1f4ef270af](../../programs/read/variants/constructed_case_2ca8ba1f4ef270af/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | FAIL / CRASH / CRASH | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [CRASH](../../results/read/tespec/current-executions.json) | [CRASH](../../results/read/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL / CRASH / CRASH | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [CRASH](../../results/read/tespec/current-executions.json) | [CRASH](../../results/read/tespec/current-executions.json) |
| `value_2` | `0` | FAIL / CRASH / CRASH | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [CRASH](../../results/read/tespec/current-executions.json) | [CRASH](../../results/read/tespec/current-executions.json) |
| `value_3` | `1` | FAIL / CRASH / CRASH | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [CRASH](../../results/read/tespec/current-executions.json) | [CRASH](../../results/read/tespec/current-executions.json) |
| `value_4` | `7` | FAIL / CRASH / CRASH | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [CRASH](../../results/read/tespec/current-executions.json) | [CRASH](../../results/read/tespec/current-executions.json) |
| `value_5` | `2147483647` | FAIL / CRASH / CRASH | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [CRASH](../../results/read/tespec/current-executions.json) | [CRASH](../../results/read/tespec/current-executions.json) |
| `null_pointer` | `null` | FAIL / CRASH / CRASH | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [CRASH](../../results/read/tespec/current-executions.json) | [CRASH](../../results/read/tespec/current-executions.json) |

## 9. read

`read-6c3c2f95e2fed026` · `source_reviewed`

- CN [constructed:case_b10ac52659429403](../../programs/read/variants/constructed_case_b10ac52659429403/cn/cn.c)，[规约声明](../../programs/read/variants/constructed_case_b10ac52659429403/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/impl_1/cn.c)
- QCP [constructed:case_b10ac52659429403](../../programs/read/variants/constructed_case_b10ac52659429403/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_3` | `1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_4` | `7` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_5` | `2147483647` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |

## 10. read

`read-dd6bc5e22ef7a76e` · `source_reviewed`

- CN [constructed:case_0b5de543ec816188](../../programs/read/variants/constructed_case_0b5de543ec816188/cn/cn.c)，[规约声明](../../programs/read/variants/constructed_case_0b5de543ec816188/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/impl_2/cn.c)
- QCP [constructed:case_0b5de543ec816188](../../programs/read/variants/constructed_case_0b5de543ec816188/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/read.broken/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483648` | FAIL / CRASH / CRASH | [PASS](../../results/read/fulminate/results.json) | [CRASH](../../results/read/tespec/current-executions.json) | [CRASH](../../results/read/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/read/fulminate/results.json) | [PASS](../../results/read/tespec/current-executions.json) | [PASS](../../results/read/tespec/current-executions.json) |
| `value_3` | `1` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_4` | `7` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
| `value_5` | `2147483647` | FAIL | [RUNTIME_FAILURE](../../results/read/fulminate/results.json) | [FAIL](../../results/read/tespec/current-executions.json) | [FAIL](../../results/read/tespec/current-executions.json) |
