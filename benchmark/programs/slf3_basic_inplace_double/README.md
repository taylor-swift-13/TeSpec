# slf3_basic_inplace_double

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/slf3_basic_inplace_double/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 8 个函数配对、52 行输入，去重后有 52 个 QCP 输入。主程序验证结果为 CN [通过](../../results/slf3_basic_inplace_double/cn/results.json)，QCP [内核通过](../../results/slf3_basic_inplace_double/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. inplace_double · 主变体

`slf3_basic_inplace_double-785a3c2d4137fb0c` · `source_reviewed`

- CN [cn_original:slf3_basic_inplace_double](../../programs/slf3_basic_inplace_double/variants/cn_original_slf3_basic_inplace_double/cn/slf3_basic_inplace_double.c)，[规约声明](../../programs/slf3_basic_inplace_double/variants/cn_original_slf3_basic_inplace_double/cn/slf3_basic_inplace_double.c)，出自 [CN 示例 slf3_basic_inplace_double.c](../../../arxiv/fulminate-cn/src/examples/slf3_basic_inplace_double.c)
- QCP [qcp_existing:dcbe29b234000beadff8](../../programs/slf3_basic_inplace_double/variants/qcp_existing_dcbe29b234000beadff8/qcp/slf3_basic_inplace_double.qcp.c)，出自 [QCP 翻译 slf3_basic_inplace_double.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf3_basic_inplace_double.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-1073741824` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_1` | `-1` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_3` | `1` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_4` | `2` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_5` | `5` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_6` | `1073741822` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_7` | `1073741823` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |

## 2. inplace_double

`slf3_basic_inplace_double-4077501949c4418f` · `source_reviewed`

- CN [constructed:case_3a48c3490509391f](../../programs/slf3_basic_inplace_double/variants/constructed_case_3a48c3490509391f/cn/cn.c)，[规约声明](../../programs/slf3_basic_inplace_double/variants/constructed_case_3a48c3490509391f/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/impl_3/cn.c)
- QCP [constructed:case_3a48c3490509391f](../../programs/slf3_basic_inplace_double/variants/constructed_case_3a48c3490509391f/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-1073741824` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_3` | `1` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_4` | `2` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_5` | `5` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_6` | `1073741822` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_7` | `1073741823` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |

## 3. inplace_double

`slf3_basic_inplace_double-2e08605560b86052` · `source_reviewed`

- CN [constructed:case_701b8ee8d8da58a9](../../programs/slf3_basic_inplace_double/variants/constructed_case_701b8ee8d8da58a9/cn/cn.c)，[规约声明](../../programs/slf3_basic_inplace_double/variants/constructed_case_701b8ee8d8da58a9/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/impl_2/cn.c)
- QCP [constructed:case_701b8ee8d8da58a9](../../programs/slf3_basic_inplace_double/variants/constructed_case_701b8ee8d8da58a9/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-1073741824` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_3` | `1` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_4` | `2` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_5` | `5` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_6` | `1073741822` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_7` | `1073741823` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |

## 4. inplace_double

`slf3_basic_inplace_double-7dc1bee5d88766ec` · `source_reviewed`

- CN [constructed:case_b11bad51122dbcea](../../programs/slf3_basic_inplace_double/variants/constructed_case_b11bad51122dbcea/cn/cn.c)，[规约声明](../../programs/slf3_basic_inplace_double/variants/constructed_case_b11bad51122dbcea/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/correct/cn.c)
- QCP [constructed:case_b11bad51122dbcea](../../programs/slf3_basic_inplace_double/variants/constructed_case_b11bad51122dbcea/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-1073741824` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_1` | `-1` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_3` | `1` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_4` | `2` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_5` | `5` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_6` | `1073741822` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_7` | `1073741823` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |

## 5. inplace_double

`slf3_basic_inplace_double-0b3252f20b61ca86` · `source_reviewed`

- CN [constructed:case_c06a959d216db1de](../../programs/slf3_basic_inplace_double/variants/constructed_case_c06a959d216db1de/cn/cn.c)，[规约声明](../../programs/slf3_basic_inplace_double/variants/constructed_case_c06a959d216db1de/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/impl_1/cn.c)
- QCP [constructed:case_c06a959d216db1de](../../programs/slf3_basic_inplace_double/variants/constructed_case_c06a959d216db1de/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-1073741824` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_2` | `0` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_3` | `1` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_4` | `2` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_5` | `5` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_6` | `1073741822` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_7` | `1073741823` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |

## 6. inplace_double

`slf3_basic_inplace_double-d32b631832db5a15` · `source_reviewed`

- CN [constructed:case_cd64220fbef61c25](../../programs/slf3_basic_inplace_double/variants/constructed_case_cd64220fbef61c25/cn/cn.c)，[规约声明](../../programs/slf3_basic_inplace_double/variants/constructed_case_cd64220fbef61c25/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/spec_3/cn.c)
- QCP [constructed:case_cd64220fbef61c25](../../programs/slf3_basic_inplace_double/variants/constructed_case_cd64220fbef61c25/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-1` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_1` | `0` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |

## 7. inplace_double

`slf3_basic_inplace_double-0d100d8861098262` · `source_reviewed`

- CN [constructed:case_e5ead8600e891361](../../programs/slf3_basic_inplace_double/variants/constructed_case_e5ead8600e891361/cn/cn.c)，[规约声明](../../programs/slf3_basic_inplace_double/variants/constructed_case_e5ead8600e891361/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/spec_1/cn.c)
- QCP [constructed:case_e5ead8600e891361](../../programs/slf3_basic_inplace_double/variants/constructed_case_e5ead8600e891361/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-1073741824` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_1` | `-1` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/slf3_basic_inplace_double/fulminate/results.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [PASS](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_3` | `1` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_4` | `2` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_5` | `5` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_6` | `1073741822` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_7` | `1073741823` | FAIL | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [FAIL](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |

## 8. inplace_double

`slf3_basic_inplace_double-488b94e9aa651c9f` · `source_reviewed`

- CN [constructed:case_f835ddd070b8a691](../../programs/slf3_basic_inplace_double/variants/constructed_case_f835ddd070b8a691/cn/cn.c)，[规约声明](../../programs/slf3_basic_inplace_double/variants/constructed_case_f835ddd070b8a691/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/spec_2/cn.c)
- QCP [constructed:case_f835ddd070b8a691](../../programs/slf3_basic_inplace_double/variants/constructed_case_f835ddd070b8a691/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/slf3_basic_inplace_double/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `0` | FAIL / CRASH / CRASH | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [CRASH](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [CRASH](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
| `value_1` | `7` | FAIL / CRASH / CRASH | [FAIL](../../results/slf3_basic_inplace_double/fulminate/results.json) | [CRASH](../../results/slf3_basic_inplace_double/tespec/current-executions.json) | [CRASH](../../results/slf3_basic_inplace_double/tespec/current-executions.json) |
