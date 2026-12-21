# runtime-extras__leaky

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/runtime-extras__leaky/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 2 个函数配对、7 行输入，去重后有 7 个 QCP 输入。主程序验证结果为 CN [接受（信任目标）](../../results/runtime-extras__leaky/cn/results.json)，QCP [内核确认反例](../../results/runtime-extras__leaky/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. leaky_get · 主变体

`runtime-extras__leaky-3fd9f7b8e71a6ab1` · `source_reviewed`

- CN [cn_original:runtime-extras__leaky.broken](../../programs/runtime-extras__leaky/variants/cn_original_runtime-extras__leaky.broken/cn/leaky.broken.c)，[规约声明](../../programs/runtime-extras__leaky/variants/cn_original_runtime-extras__leaky.broken/cn/leaky.broken.c)，出自 [CN 示例 leaky.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/leaky.broken.c)
- QCP [qcp_existing:4a049171d762c76875ee](../../programs/runtime-extras__leaky/variants/qcp_existing_4a049171d762c76875ee/qcp/leaky_get.qcp.c)，出自 [QCP 翻译 leaky_get.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/leaky_get/leaky_get.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `leaky_get_translation0_0` | `0` | FAIL | [FAIL](../../results/runtime-extras__leaky/fulminate/results.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) |
| `leaky_get_translation0_1` | `1` | FAIL | [FAIL](../../results/runtime-extras__leaky/fulminate/results.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) |
| `leaky_get_translation0_2` | `5` | FAIL | [FAIL](../../results/runtime-extras__leaky/fulminate/results.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) |
| `leaky_get_translation0_3` | `2147483647` | FAIL | [FAIL](../../results/runtime-extras__leaky/fulminate/results.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) |
| `leaky_get_translation0_4` | `4294967294` | FAIL | [FAIL](../../results/runtime-extras__leaky/fulminate/results.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) |
| `leaky_get_translation0_5` | `4294967295` | FAIL | [FAIL](../../results/runtime-extras__leaky/fulminate/results.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) |

## 2. main · 主变体

`runtime-extras__leaky-c1118c71ebcf2493` · `no_explicit_cn_contract`

- CN [cn_original:runtime-extras__leaky.broken](../../programs/runtime-extras__leaky/variants/cn_original_runtime-extras__leaky.broken/cn/leaky.broken.c)，[规约声明](../../programs/runtime-extras__leaky/variants/cn_original_runtime-extras__leaky.broken/cn/leaky.broken.c)，出自 [CN 示例 leaky.broken.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/leaky.broken.c)
- QCP [qcp_existing:4a049171d762c76875ee](../../programs/runtime-extras__leaky/variants/qcp_existing_4a049171d762c76875ee/qcp/leaky_get.qcp.c)，出自 [QCP 翻译 leaky_get.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/leaky_get/leaky_get.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_translation0_only_entry` | `null` | FAIL | [FAIL](../../results/runtime-extras__leaky/fulminate/results.json) | [FAIL](../../results/runtime-extras__leaky/tespec/current-executions.json) | [PASS](../../results/runtime-extras__leaky/tespec/current-executions.json) |
