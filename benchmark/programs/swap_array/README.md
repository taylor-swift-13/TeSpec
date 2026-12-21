# swap_array

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/swap_array/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 2 个函数配对、20 行输入，去重后有 20 个 QCP 输入。主程序验证结果为 CN [通过](../../results/swap_array/cn/results.json)，QCP [内核通过（含库假设）](../../results/swap_array/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. swap_array · 主变体

`swap_array-f823b48c4d8a5855` · `source_reviewed`

- CN [cn_original:swap_array](../../programs/swap_array/variants/cn_original_swap_array/cn/swap_array.c)，[规约声明](../../programs/swap_array/variants/cn_original_swap_array/cn/swap_array.c)，出自 [CN 示例 swap_array.c](../../../arxiv/fulminate-cn/src/examples/swap_array.c)
- QCP [qcp_existing:aa74963c9ec54dd25e1a](../../programs/swap_array/variants/qcp_existing_aa74963c9ec54dd25e1a/qcp/runtime_swap_array.qcp.c)，出自 [QCP 翻译 runtime_swap_array.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/supplemental/runtime_swap_array/runtime_swap_array.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `array_0` | `{"array":[0,0],"i":0,"j":1}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_1` | `{"array":[1,-1],"i":1,"j":0}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_2` | `{"array":[-2147483648,2147483647],"i":0,"j":1}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_3` | `{"array":[5,11,17],"i":0,"j":2}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_4` | `{"array":[5,11,17],"i":2,"j":0}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_5` | `{"array":[-3,0,4,7],"i":1,"j":3}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_6` | `{"array":[42,42,42],"i":0,"j":1}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_7` | `{"array":[0,1,2,3,4,5],"i":0,"j":5}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_8` | `{"array":[0,1,2,3,4,5],"i":2,"j":3}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_9` | `{"array":[-1,-2147483648,0,2147483647],"i":3,"j":1}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |

## 2. swap_array

`swap_array-a51e827d642e608f` · `source_reviewed`

- CN [cn_original:runtime-extras__swap_array](../../programs/swap_array/variants/cn_original_runtime-extras__swap_array/cn/swap_array.c)，[规约声明](../../programs/swap_array/variants/cn_original_runtime-extras__swap_array/cn/swap_array.c)，出自 [CN 示例 swap_array.c](../../../arxiv/fulminate-cn/src/examples/runtime-extras/swap_array.c)
- QCP [qcp_existing:941a4773bf094e5039fc](../../programs/swap_array/variants/qcp_existing_941a4773bf094e5039fc/qcp/swap_array.qcp.c)，出自 [QCP 翻译 swap_array.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/swap_array.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `array_0` | `{"array":[0,0],"i":0,"j":1}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_1` | `{"array":[1,-1],"i":1,"j":0}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_2` | `{"array":[-2147483648,2147483647],"i":0,"j":1}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_3` | `{"array":[5,11,17],"i":0,"j":2}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_4` | `{"array":[5,11,17],"i":2,"j":0}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_5` | `{"array":[-3,0,4,7],"i":1,"j":3}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_6` | `{"array":[42,42,42],"i":0,"j":1}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_7` | `{"array":[0,1,2,3,4,5],"i":0,"j":5}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_8` | `{"array":[0,1,2,3,4,5],"i":2,"j":3}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
| `array_9` | `{"array":[-1,-2147483648,0,2147483647],"i":3,"j":1}` | PASS | [PASS](../../results/swap_array/fulminate/results.json) | [PASS](../../results/swap_array/tespec/current-executions.json) | [PASS](../../results/swap_array/tespec/current-executions.json) |
