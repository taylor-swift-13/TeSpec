# runtime-extras__leaky_main

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/runtime-extras__leaky_main/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 2 个函数配对、7 行输入，去重后有 7 个 QCP 输入。主程序验证结果为 CN [接受（信任目标）](../../results/runtime-extras__leaky_main/cn/results.json)，QCP [源码已改，待重验](../../results/runtime-extras__leaky_main/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. mkref · 主变体

`runtime-extras__leaky_main-ff7398aa1b3520d4` · `source_reviewed`

- CN [cn_original:runtime-extras__leaky_main](../../programs/runtime-extras__leaky_main/variants/cn_original_runtime-extras__leaky_main/cn/leaky_main.c)，[规约声明](../../programs/runtime-extras__leaky_main/variants/cn_original_runtime-extras__leaky_main/cn/leaky_main.c)，出自 [CN 示例 leaky_main.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/leaky_main.c)
- QCP [qcp_existing:7f7cb696cd814fe6aad8](../../programs/runtime-extras__leaky_main/variants/qcp_existing_7f7cb696cd814fe6aad8/qcp/leaky_main.qcp.c)，出自 [QCP 翻译 leaky_main.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/leaky_main/leaky_main.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `mkref_translation0_0` | `0` | PASS | [PASS](../../results/runtime-extras__leaky_main/fulminate/results.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) |
| `mkref_translation0_1` | `1` | PASS | [PASS](../../results/runtime-extras__leaky_main/fulminate/results.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) |
| `mkref_translation0_2` | `5` | PASS | [PASS](../../results/runtime-extras__leaky_main/fulminate/results.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) |
| `mkref_translation0_3` | `2147483647` | PASS | [PASS](../../results/runtime-extras__leaky_main/fulminate/results.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) |
| `mkref_translation0_4` | `4294967294` | PASS | [PASS](../../results/runtime-extras__leaky_main/fulminate/results.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) |
| `mkref_translation0_5` | `4294967295` | PASS | [PASS](../../results/runtime-extras__leaky_main/fulminate/results.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) | [PASS](../../results/runtime-extras__leaky_main/tespec/current-executions.json) |

## 2. main · 主变体

`runtime-extras__leaky_main-0e39255e539d5cf9` · `client_assertions_only`

- CN [cn_original:runtime-extras__leaky_main](../../programs/runtime-extras__leaky_main/variants/cn_original_runtime-extras__leaky_main/cn/leaky_main.c)，[规约声明](../../programs/runtime-extras__leaky_main/variants/cn_original_runtime-extras__leaky_main/cn/leaky_main.c)，出自 [CN 示例 leaky_main.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/leaky_main.c)
- QCP [qcp_existing:7f7cb696cd814fe6aad8](../../programs/runtime-extras__leaky_main/variants/qcp_existing_7f7cb696cd814fe6aad8/qcp/leaky_main.qcp.c)，出自 [QCP 翻译 leaky_main.qcp.c（有修改）](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/leaky_main/leaky_main.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation0_only_entry` | `null` | FAIL | [PASS](../../results/runtime-extras__leaky_main/fulminate/results.json) | [FAIL](../../results/runtime-extras__leaky_main/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__leaky_main/tespec/current-executions.json) |
