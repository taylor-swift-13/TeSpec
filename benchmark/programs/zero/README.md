# zero

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/zero/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 9 个函数配对、46 行输入，去重后有 46 个 QCP 输入。主程序验证结果为 CN [通过](../../results/zero/cn/results.json)，QCP [内核通过](../../results/zero/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. zero · 主变体

`zero-c68a0e27170d2bb5` · `source_reviewed`

- CN [cn_original:zero](../../programs/zero/variants/cn_original_zero/cn/zero.c)，[规约声明](../../programs/zero/variants/cn_original_zero/cn/zero.c)，出自 [CN 示例 zero.c](../../../arxiv/fulminate-cn/src/examples/zero.c)
- QCP [qcp_existing:1dbbb1cdb881d04bc8ae](../../programs/zero/variants/qcp_existing_1dbbb1cdb881d04bc8ae/qcp/zero.qcp.c)，出自 [QCP 翻译 zero.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/zero.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `region_0` | `{"region_index":0,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_1` | `{"region_index":1,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_2` | `{"region_index":2,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_3` | `{"region_index":3,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_4` | `{"region_index":4,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_5` | `{"region_index":5,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |

## 2. zero

`zero-38ae6933c771cca3` · `source_reviewed`

- CN [cn_original:3](../../programs/zero/variants/cn_original_3/cn/3.c)，[规约声明](../../programs/zero/variants/cn_original_3/cn/3.c)，出自 [CN 示例 3.c](../../../arxiv/fulminate-cn/src/examples/3.c)
- QCP [qcp_existing:a27b2604e6641f49341c](../../programs/zero/variants/qcp_existing_a27b2604e6641f49341c/qcp/3.qcp.c)，出自 [QCP 翻译 3.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/3.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `region_0` | `{"region_index":0,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_1` | `{"region_index":1,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_2` | `{"region_index":2,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_3` | `{"region_index":3,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_4` | `{"region_index":4,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_5` | `{"region_index":5,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |

## 3. zero

`zero-a8c525197a13a189` · `source_reviewed`

- CN [constructed:case_f922086f4653e0fa](../../programs/zero/variants/constructed_case_f922086f4653e0fa/cn/cn.c)，[规约声明](../../programs/zero/variants/constructed_case_f922086f4653e0fa/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/correct/cn.c)
- QCP [constructed:case_f922086f4653e0fa](../../programs/zero/variants/constructed_case_f922086f4653e0fa/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/correct/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `region_0` | `{"region_index":0,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_1` | `{"region_index":1,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_2` | `{"region_index":2,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_3` | `{"region_index":3,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_4` | `{"region_index":4,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_5` | `{"region_index":5,"entry_storage":"uninitialized int storage","initial_scalar":null}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |

## 4. zero

`zero-b76095977116515c` · `source_reviewed`

- CN [constructed:case_317791dd6964fb2a](../../programs/zero/variants/constructed_case_317791dd6964fb2a/cn/cn.c)，[规约声明](../../programs/zero/variants/constructed_case_317791dd6964fb2a/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/impl_3/cn.c)
- QCP [constructed:case_317791dd6964fb2a](../../programs/zero/variants/constructed_case_317791dd6964fb2a/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/impl_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `region_0` | `{"region_index":0,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_1` | `{"region_index":1,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_2` | `{"region_index":2,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_3` | `{"region_index":3,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_4` | `{"region_index":4,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_5` | `{"region_index":5,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |

## 5. zero

`zero-62846196cdb0c753` · `source_reviewed`

- CN [constructed:case_494bedbc3a847f00](../../programs/zero/variants/constructed_case_494bedbc3a847f00/cn/cn.c)，[规约声明](../../programs/zero/variants/constructed_case_494bedbc3a847f00/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/impl_1/cn.c)
- QCP [constructed:case_494bedbc3a847f00](../../programs/zero/variants/constructed_case_494bedbc3a847f00/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/impl_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `region_0` | `{"region_index":0,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_1` | `{"region_index":1,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_2` | `{"region_index":2,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_3` | `{"region_index":3,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_4` | `{"region_index":4,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_5` | `{"region_index":5,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |

## 6. zero

`zero-5c57010a18e57e60` · `source_reviewed`

- CN [constructed:case_66e065c71f01cce1](../../programs/zero/variants/constructed_case_66e065c71f01cce1/cn/cn.c)，[规约声明](../../programs/zero/variants/constructed_case_66e065c71f01cce1/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/impl_2/cn.c)
- QCP [constructed:case_66e065c71f01cce1](../../programs/zero/variants/constructed_case_66e065c71f01cce1/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/impl_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `region_0` | `{"region_index":0,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [PASS](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_1` | `{"region_index":1,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [PASS](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |

## 7. zero

`zero-b34f4318fab9d7c1` · `source_reviewed`

- CN [constructed:case_ffb1bbe1a0e55344](../../programs/zero/variants/constructed_case_ffb1bbe1a0e55344/cn/cn.c)，[规约声明](../../programs/zero/variants/constructed_case_ffb1bbe1a0e55344/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/spec_1/cn.c)
- QCP [constructed:case_ffb1bbe1a0e55344](../../programs/zero/variants/constructed_case_ffb1bbe1a0e55344/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/spec_1/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `region_0` | `{"region_index":0,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_1` | `{"region_index":1,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_2` | `{"region_index":2,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_3` | `{"region_index":3,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_4` | `{"region_index":4,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_5` | `{"region_index":5,"entry_storage":"uninitialized int storage","initial_scalar":null}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |

## 8. zero

`zero-c89533f113097f48` · `source_reviewed`

- CN [constructed:case_8f539f0dc9cdc321](../../programs/zero/variants/constructed_case_8f539f0dc9cdc321/cn/cn.c)，[规约声明](../../programs/zero/variants/constructed_case_8f539f0dc9cdc321/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/spec_2/cn.c)
- QCP [constructed:case_8f539f0dc9cdc321](../../programs/zero/variants/constructed_case_8f539f0dc9cdc321/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/spec_2/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `region_0` | `{"region_index":0,"entry_storage":"no footprint in contract","initial_scalar":null}` | FAIL / CRASH / CRASH | [FAIL](../../results/zero/fulminate/results.json) | [CRASH](../../results/zero/tespec/current-executions.json) | [CRASH](../../results/zero/tespec/current-executions.json) |
| `region_1` | `{"region_index":1,"entry_storage":"no footprint in contract","initial_scalar":null}` | FAIL / CRASH / CRASH | [FAIL](../../results/zero/fulminate/results.json) | [CRASH](../../results/zero/tespec/current-executions.json) | [CRASH](../../results/zero/tespec/current-executions.json) |

## 9. zero

`zero-286908f61b051059` · `source_reviewed`

- CN [constructed:case_5473d56c15ac6c58](../../programs/zero/variants/constructed_case_5473d56c15ac6c58/cn/cn.c)，[规约声明](../../programs/zero/variants/constructed_case_5473d56c15ac6c58/cn/cn.c)，出自 [配对变体 cn.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/spec_3/cn.c)
- QCP [constructed:case_5473d56c15ac6c58](../../programs/zero/variants/constructed_case_5473d56c15ac6c58/qcp/qcp.c)，出自 [配对变体 qcp.c](../../../arxiv/benchmark-support/selection/paired-mutations/cases/3/spec_3/qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `region_0` | `{"region_index":0,"entry_storage":"owned initialized int","initial_scalar":-2147483648}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_1` | `{"region_index":1,"entry_storage":"owned initialized int","initial_scalar":-1}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_2` | `{"region_index":2,"entry_storage":"owned initialized int","initial_scalar":0}` | PASS | [PASS](../../results/zero/fulminate/results.json) | [PASS](../../results/zero/tespec/current-executions.json) | [PASS](../../results/zero/tespec/current-executions.json) |
| `region_3` | `{"region_index":3,"entry_storage":"owned initialized int","initial_scalar":1}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_4` | `{"region_index":4,"entry_storage":"owned initialized int","initial_scalar":7}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
| `region_5` | `{"region_index":5,"entry_storage":"owned initialized int","initial_scalar":2147483647}` | FAIL | [FAIL](../../results/zero/fulminate/results.json) | [FAIL](../../results/zero/tespec/current-executions.json) | [FAIL](../../results/zero/tespec/current-executions.json) |
