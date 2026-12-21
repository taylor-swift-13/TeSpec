# runtime-extras__same_func_malloc_free

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/runtime-extras__same_func_malloc_free/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 6 个函数配对、21 行输入，去重后有 21 个 QCP 输入。主程序验证结果为 CN [接受（信任目标）](../../results/runtime-extras__same_func_malloc_free/cn/results.json)，QCP [内核通过（含库假设）](../../results/runtime-extras__same_func_malloc_free/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. deref · 主变体

`runtime-extras__same_func_malloc_free-e643d3d16954134c` · `source_reviewed`

- CN [cn_original:runtime-extras__same_func_malloc_free](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，[规约声明](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，出自 [CN 示例 same_func_malloc_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/same_func_malloc_free.c)
- QCP [qcp_existing:596e4eabc2173c5813b1](../../programs/runtime-extras__same_func_malloc_free/variants/qcp_existing_596e4eabc2173c5813b1/qcp/same_func_asserted.qcp.c)，出自 [QCP 翻译 same_func_asserted.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/same_func_asserted/same_func_asserted.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `deref_translation0_0` | `0` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation0_1` | `1` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation0_2` | `5` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation0_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation0_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation0_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |

## 2. main · 主变体

`runtime-extras__same_func_malloc_free-fc0fe2ce5bebc40b` · `client_assertions_only`

- CN [cn_original:runtime-extras__same_func_malloc_free](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，[规约声明](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，出自 [CN 示例 same_func_malloc_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/same_func_malloc_free.c)
- QCP [qcp_existing:596e4eabc2173c5813b1](../../programs/runtime-extras__same_func_malloc_free/variants/qcp_existing_596e4eabc2173c5813b1/qcp/same_func_asserted.qcp.c)，出自 [QCP 翻译 same_func_asserted.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/same_func_asserted/same_func_asserted.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation0_only_entry` | `null` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |

## 3. deref

`runtime-extras__same_func_malloc_free-2984d0f3087fe9e2` · `source_reviewed`

- CN [cn_original:runtime-extras__same_func_malloc_free](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，[规约声明](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，出自 [CN 示例 same_func_malloc_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/same_func_malloc_free.c)
- QCP [qcp_existing:2ccf5e5701a79da083e0](../../programs/runtime-extras__same_func_malloc_free/variants/qcp_existing_2ccf5e5701a79da083e0/qcp/same_func_malloc_free.qcp.c)，出自 [QCP 翻译 same_func_malloc_free.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/same_func_malloc_free/same_func_malloc_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `deref_translation1_0` | `0` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation1_1` | `1` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation1_2` | `5` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation1_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation1_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation1_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |

## 4. main

`runtime-extras__same_func_malloc_free-60dd782564927dd9` · `client_assertions_only`

- CN [cn_original:runtime-extras__same_func_malloc_free](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，[规约声明](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，出自 [CN 示例 same_func_malloc_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/same_func_malloc_free.c)
- QCP [qcp_existing:2ccf5e5701a79da083e0](../../programs/runtime-extras__same_func_malloc_free/variants/qcp_existing_2ccf5e5701a79da083e0/qcp/same_func_malloc_free.qcp.c)，出自 [QCP 翻译 same_func_malloc_free.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/same_func_malloc_free/same_func_malloc_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation1_only_entry` | `null` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |

## 5. deref

`runtime-extras__same_func_malloc_free-2fea3f5d9246f1bc` · `source_reviewed`

- CN [cn_original:runtime-extras__same_func_malloc_free](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，[规约声明](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，出自 [CN 示例 same_func_malloc_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/same_func_malloc_free.c)
- QCP [qcp_existing:81cb057c66ee17fc667d](../../programs/runtime-extras__same_func_malloc_free/variants/qcp_existing_81cb057c66ee17fc667d/qcp/single-free.c)，出自 [QCP 翻译 single-free.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/single-free.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `deref_translation2_0` | `0` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation2_1` | `1` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation2_2` | `5` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation2_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation2_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
| `deref_translation2_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |

## 6. main

`runtime-extras__same_func_malloc_free-62e7ca871c269cca` · `client_assertions_only`

- CN [cn_original:runtime-extras__same_func_malloc_free](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，[规约声明](../../programs/runtime-extras__same_func_malloc_free/variants/cn_original_runtime-extras__same_func_malloc_free/cn/same_func_malloc_free.c)，出自 [CN 示例 same_func_malloc_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/same_func_malloc_free.c)
- QCP [qcp_existing:81cb057c66ee17fc667d](../../programs/runtime-extras__same_func_malloc_free/variants/qcp_existing_81cb057c66ee17fc667d/qcp/single-free.c)，出自 [QCP 翻译 single-free.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/single-free.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation2_only_entry` | `null` | PASS | [PASS](../../results/runtime-extras__same_func_malloc_free/fulminate/results.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__same_func_malloc_free/tespec/current-executions.json) |
