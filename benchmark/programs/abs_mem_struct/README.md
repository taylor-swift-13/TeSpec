# abs_mem_struct

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/abs_mem_struct/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 1 个函数配对、7 行输入，去重后有 7 个 QCP 输入。主程序验证结果为 CN [通过](../../results/abs_mem_struct/cn/results.json)，QCP [内核通过](../../results/abs_mem_struct/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. abs_y · 主变体

`abs_mem_struct-301d9b8ccfee8202` · `source_reviewed`

- CN [cn_original:abs_mem_struct](../../programs/abs_mem_struct/variants/cn_original_abs_mem_struct/cn/abs_mem_struct.c)，[规约声明](../../programs/abs_mem_struct/variants/cn_original_abs_mem_struct/cn/abs_mem_struct.c)，出自 [CN 示例 abs_mem_struct.c](../../../arxiv/fulminate-cn/src/examples/abs_mem_struct.c)
- QCP [qcp_existing:74fd4027b01ad1c4ed90](../../programs/abs_mem_struct/variants/qcp_existing_74fd4027b01ad1c4ed90/qcp/abs_mem_struct.qcp.c)，出自 [QCP 翻译 abs_mem_struct.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/abs_mem_struct.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-2147483647` | PASS | [PASS](../../results/abs_mem_struct/fulminate/results.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) |
| `value_1` | `-7` | PASS | [PASS](../../results/abs_mem_struct/fulminate/results.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) |
| `value_2` | `-1` | PASS | [PASS](../../results/abs_mem_struct/fulminate/results.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) |
| `value_3` | `0` | PASS | [PASS](../../results/abs_mem_struct/fulminate/results.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) |
| `value_4` | `1` | PASS | [PASS](../../results/abs_mem_struct/fulminate/results.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) |
| `value_5` | `7` | PASS | [PASS](../../results/abs_mem_struct/fulminate/results.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) |
| `value_6` | `2147483647` | PASS | [PASS](../../results/abs_mem_struct/fulminate/results.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) | [PASS](../../results/abs_mem_struct/tespec/current-executions.json) |
