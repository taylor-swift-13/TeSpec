# runtime-extras__return_owned_local

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/runtime-extras__return_owned_local/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 3 个函数配对、13 行输入，去重后有 13 个 QCP 输入。主程序验证结果为 CN [接受（信任负例目标）](../../results/runtime-extras__return_owned_local/cn/results.json)，QCP [源码已改，待重验](../../results/runtime-extras__return_owned_local/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. get · 主变体

`runtime-extras__return_owned_local-72641443e2dfed14` · `source_reviewed`

- CN [cn_original:runtime-extras__return_owned_local.broken](../../programs/runtime-extras__return_owned_local/variants/cn_original_runtime-extras__return_owned_local.broken/cn/return_owned_local.broken.c)，[规约声明](../../programs/runtime-extras__return_owned_local/variants/cn_original_runtime-extras__return_owned_local.broken/cn/return_owned_local.broken.c)，出自 [CN 示例 return_owned_local.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/return_owned_local.broken.c)
- QCP [qcp_existing:9f26a4f96b4ba72eb014](../../programs/runtime-extras__return_owned_local/variants/qcp_existing_9f26a4f96b4ba72eb014/qcp/return_owned_local.qcp.c)，出自 [QCP 翻译 return_owned_local.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/return_owned_local/return_owned_local.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `get_0` | `0` | PASS | [PASS](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
| `get_1` | `1` | PASS | [PASS](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
| `get_2` | `5` | PASS | [PASS](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
| `get_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
| `get_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
| `get_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [PASS](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |

## 2. bad · 主变体

`runtime-extras__return_owned_local-a6c1c54fa98057b2` · `source_reviewed`

- CN [cn_original:runtime-extras__return_owned_local.broken](../../programs/runtime-extras__return_owned_local/variants/cn_original_runtime-extras__return_owned_local.broken/cn/return_owned_local.broken.c)，[规约声明](../../programs/runtime-extras__return_owned_local/variants/cn_original_runtime-extras__return_owned_local.broken/cn/return_owned_local.broken.c)，出自 [CN 示例 return_owned_local.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/return_owned_local.broken.c)
- QCP [qcp_existing:9f26a4f96b4ba72eb014](../../programs/runtime-extras__return_owned_local/variants/qcp_existing_9f26a4f96b4ba72eb014/qcp/return_owned_local.qcp.c)，出自 [QCP 翻译 return_owned_local.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/return_owned_local/return_owned_local.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `bad_0` | `0` | FAIL | [FAIL](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
| `bad_1` | `1` | FAIL | [FAIL](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
| `bad_2` | `5` | FAIL | [FAIL](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
| `bad_3` | `2147483647` | FAIL | [FAIL](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
| `bad_4` | `4294967294` | FAIL | [FAIL](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
| `bad_5` | `4294967295` | FAIL | [FAIL](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |

## 3. main · 主变体

`runtime-extras__return_owned_local-9ef6cb1e3d14aa08` · `client_assertions_only`

- CN [cn_original:runtime-extras__return_owned_local.broken](../../programs/runtime-extras__return_owned_local/variants/cn_original_runtime-extras__return_owned_local.broken/cn/return_owned_local.broken.c)，[规约声明](../../programs/runtime-extras__return_owned_local/variants/cn_original_runtime-extras__return_owned_local.broken/cn/return_owned_local.broken.c)，出自 [CN 示例 return_owned_local.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/return_owned_local.broken.c)
- QCP [qcp_existing:9f26a4f96b4ba72eb014](../../programs/runtime-extras__return_owned_local/variants/qcp_existing_9f26a4f96b4ba72eb014/qcp/return_owned_local.qcp.c)，出自 [QCP 翻译 return_owned_local.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/return_owned_local/return_owned_local.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_client_only_entry` | `null` | FAIL | [FAIL](../../results/runtime-extras__return_owned_local/fulminate/results.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__return_owned_local/tespec/current-executions.json) |
