# const_example_lessgood

[全部题目](../../README.md) · [配对计划](evaluation-plan.json) · [结果和成本](../../results/const_example_lessgood/result-cost.md) · [统计口径](../../cn-qcp/README.md)

本组有 1 个函数配对、1 行输入，去重后有 1 个 QCP 输入。主程序验证结果为 CN [通过](../../results/const_example_lessgood/cn/results.json)，QCP [内核通过](../../results/const_example_lessgood/qcp/results.json)。

预期相同时只写一次，分列时依次为 Fulminate、TeSpec inline、TeSpec modular。后三列为归档实测。点击状态查看回执，具体行号和故障码见[输入表](../../cn-qcp/cases.csv)。带链接的输入使用专用 QCP 源文件。出处标有“有修改”表示当前文件与来源文件字节不同。

## 1. main · 主变体

`const_example_lessgood-2aa4d37981ec2ea6` · `client_assertions_only`

- CN [cn_original:const_example_lessgood](../../programs/const_example_lessgood/variants/cn_original_const_example_lessgood/cn/const_example_lessgood.c)，[规约声明](../../programs/const_example_lessgood/variants/cn_original_const_example_lessgood/cn/const_example_lessgood.c)，出自 [CN 示例 const_example_lessgood.c（有修改）](../../../arxiv/fulminate-cn/src/examples/const_example_lessgood.c)
- QCP [qcp_existing:2f8562baae6d71cbd3ef](../../programs/const_example_lessgood/variants/qcp_existing_2f8562baae6d71cbd3ef/qcp/const_example_lessgood.qcp.c)，出自 [QCP 翻译 const_example_lessgood.qcp.c](../../../arxiv/benchmark-support/selection/qcp-migration/simple/const_example_lessgood.qcp.c)

| 输入 ID | 输入值 | 预期 | Fulminate | TeSpec inline | TeSpec modular |
| --- | --- | --- | --- | --- | --- |
| `original_main_only_entry` | `null` | PASS | [PASS](../../results/const_example_lessgood/fulminate/results.json) | [PASS](../../results/const_example_lessgood/tespec/current-executions.json) | [PASS](../../results/const_example_lessgood/tespec/current-executions.json) |
