# abs_mem

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/abs_mem/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 1 个函数配对、7 行输入，去重后有 7 个 QCP 输入。主程序验证结果为 CN [通过](../../results/abs_mem/cn/results.json)，QCP [内核通过](../../results/abs_mem/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. abs_mem · 主变体

`abs_mem-8939f2c2e9e7ddbb` · `source_reviewed`

- CN [cn_original:abs_mem](../../programs/abs_mem/variants/cn_original_abs_mem/cn/abs_mem.c)，[规约声明](../../programs/abs_mem/variants/cn_original_abs_mem/cn/abs_mem.c)，出自 [CN 示例 abs_mem.c](../../../arxiv/fulminate-cn/src/examples/abs_mem.c)
- QCP [qcp_existing:e65b2638921bc5c296d1](../../programs/abs_mem/variants/qcp_existing_e65b2638921bc5c296d1/qcp/abs_mem.qcp.c)，出自 [QCP 翻译 abs_mem.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/abs_mem.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483647` | PASS | [PASS](../../results/abs_mem/fulminate/results.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) |
| `value_1` | `-7` | PASS | [PASS](../../results/abs_mem/fulminate/results.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) |
| `value_2` | `-1` | PASS | [PASS](../../results/abs_mem/fulminate/results.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) |
| `value_3` | `0` | PASS | [PASS](../../results/abs_mem/fulminate/results.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) |
| `value_4` | `1` | PASS | [PASS](../../results/abs_mem/fulminate/results.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) |
| `value_5` | `7` | PASS | [PASS](../../results/abs_mem/fulminate/results.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) |
| `value_6` | `2147483647` | PASS | [PASS](../../results/abs_mem/fulminate/results.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) | [PASS](../../results/abs_mem/tespec/current-executions.json) |
