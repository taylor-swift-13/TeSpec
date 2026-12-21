# runtime-extras__double_free

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/runtime-extras__double_free/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 4 个函数配对、14 行输入，去重后有 14 个 QCP 输入。主程序验证结果为 CN [接受（信任目标）](../../results/runtime-extras__double_free/cn/results.json)，QCP [源码已改，待重验](../../results/runtime-extras__double_free/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. deref · 主变体

`runtime-extras__double_free-156b748a361eb6ec` · `source_reviewed`

- CN [cn_original:runtime-extras__double_free.broken](../../programs/runtime-extras__double_free/variants/cn_original_runtime-extras__double_free.broken/cn/double_free.broken.c)，[规约声明](../../programs/runtime-extras__double_free/variants/cn_original_runtime-extras__double_free.broken/cn/double_free.broken.c)，出自 [CN 示例 double_free.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/double_free.broken.c)
- QCP [qcp_existing:45f9f4ea9a2e0cbc50db](../../programs/runtime-extras__double_free/variants/qcp_existing_45f9f4ea9a2e0cbc50db/qcp/double_free.qcp.c)，出自 [QCP 翻译 double_free.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/double_free/double_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `deref_translation0_0` | `0` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |
| `deref_translation0_1` | `1` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |
| `deref_translation0_2` | `5` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |
| `deref_translation0_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |
| `deref_translation0_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |
| `deref_translation0_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |

## 2. main · 主变体

`runtime-extras__double_free-3f92f36719ad5aa5` · `client_assertions_only`

- CN [cn_original:runtime-extras__double_free.broken](../../programs/runtime-extras__double_free/variants/cn_original_runtime-extras__double_free.broken/cn/double_free.broken.c)，[规约声明](../../programs/runtime-extras__double_free/variants/cn_original_runtime-extras__double_free.broken/cn/double_free.broken.c)，出自 [CN 示例 double_free.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/double_free.broken.c)
- QCP [qcp_existing:45f9f4ea9a2e0cbc50db](../../programs/runtime-extras__double_free/variants/qcp_existing_45f9f4ea9a2e0cbc50db/qcp/double_free.qcp.c)，出自 [QCP 翻译 double_free.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/double_free/double_free.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation0_only_entry` | `null` | FAIL | [FAIL](../../results/runtime-extras__double_free/fulminate/results.json) | [UNKNOWN](../../results/runtime-extras__double_free/tespec/current-executions.json) | [UNKNOWN](../../results/runtime-extras__double_free/tespec/current-executions.json) |

## 3. deref

`runtime-extras__double_free-821b47a38224cfa4` · `source_reviewed`

- CN [cn_original:runtime-extras__double_free.broken](../../programs/runtime-extras__double_free/variants/cn_original_runtime-extras__double_free.broken/cn/double_free.broken.c)，[规约声明](../../programs/runtime-extras__double_free/variants/cn_original_runtime-extras__double_free.broken/cn/double_free.broken.c)，出自 [CN 示例 double_free.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/double_free.broken.c)
- QCP [qcp_existing:8932bb7fdca5206957fc](../../programs/runtime-extras__double_free/variants/qcp_existing_8932bb7fdca5206957fc/qcp/double-free.c)，出自 [QCP 翻译 double-free.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/double-free.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `deref_translation1_0` | `0` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |
| `deref_translation1_1` | `1` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |
| `deref_translation1_2` | `5` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |
| `deref_translation1_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |
| `deref_translation1_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |
| `deref_translation1_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__double_free/fulminate/results.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) | [PASS](../../results/runtime-extras__double_free/tespec/current-executions.json) |

## 4. main

`runtime-extras__double_free-5ae6683714a992bf` · `client_assertions_only`

- CN [cn_original:runtime-extras__double_free.broken](../../programs/runtime-extras__double_free/variants/cn_original_runtime-extras__double_free.broken/cn/double_free.broken.c)，[规约声明](../../programs/runtime-extras__double_free/variants/cn_original_runtime-extras__double_free.broken/cn/double_free.broken.c)，出自 [CN 示例 double_free.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/double_free.broken.c)
- QCP [qcp_existing:8932bb7fdca5206957fc](../../programs/runtime-extras__double_free/variants/qcp_existing_8932bb7fdca5206957fc/qcp/double-free.c)，出自 [QCP 翻译 double-free.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/cases/double-free.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation1_only_entry` | `null` | FAIL | [FAIL](../../results/runtime-extras__double_free/fulminate/results.json) | [UNKNOWN](../../results/runtime-extras__double_free/tespec/current-executions.json) | [UNKNOWN](../../results/runtime-extras__double_free/tespec/current-executions.json) |
