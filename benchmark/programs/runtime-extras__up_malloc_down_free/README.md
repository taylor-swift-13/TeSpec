# runtime-extras__up_malloc_down_free

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/runtime-extras__up_malloc_down_free/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 4 个函数配对、14 行输入，去重后有 14 个 QCP 输入。主程序验证结果为 CN [接受（信任目标）](../../results/runtime-extras__up_malloc_down_free/cn/results.json)，QCP [源码已改，待重验](../../results/runtime-extras__up_malloc_down_free/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. mkref · 主变体

`runtime-extras__up_malloc_down_free-9a4891990dfb81d9` · `source_reviewed`

- CN [cn_original:runtime-extras__up_malloc_down_free](../../programs/runtime-extras__up_malloc_down_free/variants/cn_original_runtime-extras__up_malloc_down_free/cn/up_malloc_down_free.c)，[规约声明](../../programs/runtime-extras__up_malloc_down_free/variants/cn_original_runtime-extras__up_malloc_down_free/cn/up_malloc_down_free.c)，出自 [CN 示例 up_malloc_down_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/up_malloc_down_free.c)
- QCP [qcp_existing:beff3e7be9601196f445](../../programs/runtime-extras__up_malloc_down_free/variants/qcp_existing_beff3e7be9601196f445/qcp/up_malloc_down_free.qcp.c)，出自 [QCP 翻译 up_malloc_down_free.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/up_malloc_down_free/up_malloc_down_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `mkref_translation0_0` | `0` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
| `mkref_translation0_1` | `1` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
| `mkref_translation0_2` | `5` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
| `mkref_translation0_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
| `mkref_translation0_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
| `mkref_translation0_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |

## 2. main · 主变体

`runtime-extras__up_malloc_down_free-08a0f5db577adb01` · `client_assertions_only`

- CN [cn_original:runtime-extras__up_malloc_down_free](../../programs/runtime-extras__up_malloc_down_free/variants/cn_original_runtime-extras__up_malloc_down_free/cn/up_malloc_down_free.c)，[规约声明](../../programs/runtime-extras__up_malloc_down_free/variants/cn_original_runtime-extras__up_malloc_down_free/cn/up_malloc_down_free.c)，出自 [CN 示例 up_malloc_down_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/up_malloc_down_free.c)
- QCP [qcp_existing:beff3e7be9601196f445](../../programs/runtime-extras__up_malloc_down_free/variants/qcp_existing_beff3e7be9601196f445/qcp/up_malloc_down_free.qcp.c)，出自 [QCP 翻译 up_malloc_down_free.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/up_malloc_down_free/up_malloc_down_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation0_only_entry` | `null` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |

## 3. mkref

`runtime-extras__up_malloc_down_free-6f154a23615d6c9f` · `source_reviewed`

- CN [cn_original:runtime-extras__up_malloc_down_free](../../programs/runtime-extras__up_malloc_down_free/variants/cn_original_runtime-extras__up_malloc_down_free/cn/up_malloc_down_free.c)，[规约声明](../../programs/runtime-extras__up_malloc_down_free/variants/cn_original_runtime-extras__up_malloc_down_free/cn/up_malloc_down_free.c)，出自 [CN 示例 up_malloc_down_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/up_malloc_down_free.c)
- QCP [qcp_existing:8b4aebce8eb90b435ae7](../../programs/runtime-extras__up_malloc_down_free/variants/qcp_existing_8b4aebce8eb90b435ae7/qcp/up_free_asserted.qcp.c)，出自 [QCP 翻译 up_free_asserted.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/up_free_asserted/up_free_asserted.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `mkref_translation1_0` | `0` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
| `mkref_translation1_1` | `1` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
| `mkref_translation1_2` | `5` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
| `mkref_translation1_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
| `mkref_translation1_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
| `mkref_translation1_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |

## 4. main

`runtime-extras__up_malloc_down_free-a18c381219635118` · `client_assertions_only`

- CN [cn_original:runtime-extras__up_malloc_down_free](../../programs/runtime-extras__up_malloc_down_free/variants/cn_original_runtime-extras__up_malloc_down_free/cn/up_malloc_down_free.c)，[规约声明](../../programs/runtime-extras__up_malloc_down_free/variants/cn_original_runtime-extras__up_malloc_down_free/cn/up_malloc_down_free.c)，出自 [CN 示例 up_malloc_down_free.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/up_malloc_down_free.c)
- QCP [qcp_existing:8b4aebce8eb90b435ae7](../../programs/runtime-extras__up_malloc_down_free/variants/qcp_existing_8b4aebce8eb90b435ae7/qcp/up_free_asserted.qcp.c)，出自 [QCP 翻译 up_free_asserted.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/up_free_asserted/up_free_asserted.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation1_only_entry` | `null` | PASS | [PASS](../../results/runtime-extras__up_malloc_down_free/fulminate/results.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__up_malloc_down_free/tespec/current-executions.json) |
