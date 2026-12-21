# slf_quadruple_mem

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/slf_quadruple_mem/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 1 个函数配对、7 行输入，去重后有 7 个 QCP 输入。主程序验证结果为 CN [通过](../../results/slf_quadruple_mem/cn/results.json)，QCP [内核通过](../../results/slf_quadruple_mem/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. quadruple_mem · 主变体

`slf_quadruple_mem-2d2db3e1248593c3` · `source_reviewed`

- CN [cn_original:slf_quadruple_mem](../../programs/slf_quadruple_mem/variants/cn_original_slf_quadruple_mem/cn/slf_quadruple_mem.c)，[规约声明](../../programs/slf_quadruple_mem/variants/cn_original_slf_quadruple_mem/cn/slf_quadruple_mem.c)，出自 [CN 示例 slf_quadruple_mem.c](../../../arxiv/fulminate-cn/src/examples/slf_quadruple_mem.c)
- QCP [qcp_existing:a576b2f94c86edf59bb7](../../programs/slf_quadruple_mem/variants/qcp_existing_a576b2f94c86edf59bb7/qcp/slf_quadruple_mem.qcp.c)，出自 [QCP 翻译 slf_quadruple_mem.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/slf_quadruple_mem.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `value_0` | `-536870912` | PASS | [PASS](../../results/slf_quadruple_mem/fulminate/results.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) |
| `value_1` | `-1` | PASS | [PASS](../../results/slf_quadruple_mem/fulminate/results.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) |
| `value_2` | `0` | PASS | [PASS](../../results/slf_quadruple_mem/fulminate/results.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) |
| `value_3` | `1` | PASS | [PASS](../../results/slf_quadruple_mem/fulminate/results.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) |
| `value_4` | `20` | PASS | [PASS](../../results/slf_quadruple_mem/fulminate/results.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) |
| `value_5` | `536870910` | PASS | [PASS](../../results/slf_quadruple_mem/fulminate/results.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) |
| `value_6` | `536870911` | PASS | [PASS](../../results/slf_quadruple_mem/fulminate/results.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) | [PASS](../../results/slf_quadruple_mem/tespec/current-executions.json) |
