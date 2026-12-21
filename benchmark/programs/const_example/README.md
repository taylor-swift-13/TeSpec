# const_example

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/const_example/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 1 个函数配对、7 行输入，去重后有 7 个 QCP 输入。主程序验证结果为 CN [通过](../../results/const_example/cn/results.json)，QCP [内核通过](../../results/const_example/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. foo · 主变体

`const_example-e67dd8a2d89c1656` · `source_reviewed`

- CN [cn_original:const_example](../../programs/const_example/variants/cn_original_const_example/cn/const_example.c)，[规约声明](../../programs/const_example/variants/cn_original_const_example/cn/const_example.c)，出自 [CN 示例 const_example.c](../../../arxiv/fulminate-cn/src/examples/const_example.c)
- QCP [qcp_existing:c09722062f76f64026da](../../programs/const_example/variants/qcp_existing_c09722062f76f64026da/qcp/const_example.qcp.c)，出自 [QCP 翻译 const_example.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/const_example.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `x_0` | `-2147483648` | PASS | [PASS](../../results/const_example/fulminate/results.json) | [PASS](../../results/const_example/tespec/current-executions.json) | [PASS](../../results/const_example/tespec/current-executions.json) |
| `x_1` | `-100` | PASS | [PASS](../../results/const_example/fulminate/results.json) | [PASS](../../results/const_example/tespec/current-executions.json) | [PASS](../../results/const_example/tespec/current-executions.json) |
| `x_2` | `-1` | PASS | [PASS](../../results/const_example/fulminate/results.json) | [PASS](../../results/const_example/tespec/current-executions.json) | [PASS](../../results/const_example/tespec/current-executions.json) |
| `x_3` | `0` | PASS | [PASS](../../results/const_example/fulminate/results.json) | [PASS](../../results/const_example/tespec/current-executions.json) | [PASS](../../results/const_example/tespec/current-executions.json) |
| `x_4` | `1` | PASS | [PASS](../../results/const_example/fulminate/results.json) | [PASS](../../results/const_example/tespec/current-executions.json) | [PASS](../../results/const_example/tespec/current-executions.json) |
| `x_5` | `5` | PASS | [PASS](../../results/const_example/fulminate/results.json) | [PASS](../../results/const_example/tespec/current-executions.json) | [PASS](../../results/const_example/tespec/current-executions.json) |
| `x_6` | `2147483647` | PASS | [PASS](../../results/const_example/fulminate/results.json) | [PASS](../../results/const_example/tespec/current-executions.json) | [PASS](../../results/const_example/tespec/current-executions.json) |
