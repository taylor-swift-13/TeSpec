# add_two_array

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/add_two_array/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 1 个函数配对、8 行输入，去重后有 8 个 QCP 输入。主程序验证结果为 CN [通过](../../results/add_two_array/cn/results.json)，QCP [内核通过（含库假设）](../../results/add_two_array/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. array_read_two · 主变体

`add_two_array-cda95598edd7f009` · `source_reviewed`

- CN [cn_original:add_two_array](../../programs/add_two_array/variants/cn_original_add_two_array/cn/add_two_array.c)，[规约声明](../../programs/add_two_array/variants/cn_original_add_two_array/cn/add_two_array.c)，出自 [CN 示例 add_two_array.c](../../../arxiv/fulminate-cn/src/examples/add_two_array.c)
- QCP [qcp_existing:5736a18fda591af6509c](../../programs/add_two_array/variants/qcp_existing_5736a18fda591af6509c/qcp/add_two_array.qcp.c)，出自 [QCP 翻译 add_two_array.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/add_two_array.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `array_0` | `{"array":[0,0],"i":0,"j":1}` | PASS | [PASS](../../results/add_two_array/fulminate/results.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) |
| `array_1` | `{"array":[1,2],"i":1,"j":0}` | PASS | [PASS](../../results/add_two_array/fulminate/results.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) |
| `array_2` | `{"array":[4294967295,1],"i":0,"j":1}` | PASS | [PASS](../../results/add_two_array/fulminate/results.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) |
| `array_3` | `{"array":[4294967295,4294967295],"i":1,"j":0}` | PASS | [PASS](../../results/add_two_array/fulminate/results.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) |
| `array_4` | `{"array":[0,2,3,4],"i":0,"j":3}` | PASS | [PASS](../../results/add_two_array/fulminate/results.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) |
| `array_5` | `{"array":[2,3,5,7,11],"i":3,"j":2}` | PASS | [PASS](../../results/add_two_array/fulminate/results.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) |
| `array_6` | `{"array":[2,3,5,7,11],"i":0,"j":4}` | PASS | [PASS](../../results/add_two_array/fulminate/results.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) |
| `array_7` | `{"array":[2147483648,2147483648,9],"i":1,"j":0}` | PASS | [PASS](../../results/add_two_array/fulminate/results.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) | [PASS](../../results/add_two_array/tespec/current-executions.json) |
